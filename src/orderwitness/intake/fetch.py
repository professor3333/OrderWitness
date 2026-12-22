"""Fetch a recorded delivery's stream and capture its incident (ADR 0034).

The App asks for a token scoped to the delivery's repository, finds the run's
one ``orderwitness-events`` artifact, checks that it is the delivery's run,
repository and commit, and downloads it within bounds. The archive is opened
in memory. The stream and any incident are kept beside the ledger, named by
their SHA-256, and the ledger records the outcome once.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

from orderwitness.intake.capture import MAX_CAPTURED_BYTES, capture_incident
from orderwitness.intake.github import GitHubApp, GitHubRefusedError, Scope
from orderwitness.intake.webhook import Allowlist
from orderwitness.ledger.records import (
    DELIVERY_REASON_MAX,
    Delivery,
    Fetch,
    FetchCode,
    IntakeCode,
)
from orderwitness.ledger.store import Ledger
from orderwitness.models.incident import IncidentManifest

STREAM_FILE = "ow-events.jsonl"
ARCHIVE_OVERHEAD = 64 * 1024
"""Room for the zip's headers and directory around a stream at its largest."""
MAX_ARCHIVE_BYTES = MAX_CAPTURED_BYTES + ARCHIVE_OVERHEAD


class SkippedError(Exception):
    """The allowlist no longer covers the delivery, so it is not fetched and nothing is recorded."""


@dataclass(frozen=True)
class Stores:
    """Where fetched streams and captured incidents are kept, beside the ledger."""

    streams: Path
    incidents: Path

    @classmethod
    def beside(cls, ledger: Path) -> Stores:
        return cls(Path(f"{ledger}.streams"), Path(f"{ledger}.incidents"))

    def stream(self, sha256: str) -> Path:
        return self.streams / f"{sha256}.jsonl"

    def incident(self, digest: str) -> Path:
        return self.incidents / f"{digest}.json"


class _NotTheStreamError(Exception):
    def __init__(self, code: FetchCode, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.reason = reason


def fetch_delivery(
    ledger: Ledger, delivery: Delivery, *, app: GitHubApp, allowlist: Allowlist, stores: Stores
) -> Fetch:
    """Fetch one recorded delivery's stream, capture it, and record the outcome once.

    A refusal or a stream that gives no incident is recorded with its reason. GitHub being
    unreachable raises ``GitHubUnavailableError`` and records nothing, so a later fetch tries
    again. A delivery fetched before gets its recorded outcome back.
    """
    found = ledger.fetch(delivery.installation, delivery.delivery_id)
    if found is not None:
        return found
    if delivery.code is not IntakeCode.RECORDED:
        raise ValueError(f"delivery {delivery.delivery_id} was not recorded, so it is not fetched")
    approved = allowlist.approved(delivery.installation)
    if approved is None or approved.repository_id != delivery.repository_id:
        raise SkippedError(
            f"installation {delivery.installation} no longer reports on repository"
            f" {delivery.repository_id}; change the allowlist to fetch it"
        )
    if delivery.sha is None or delivery.workflow_run_id is None:
        raise ValueError(f"delivery {delivery.delivery_id} recorded no run to fetch")
    repository = approved.repository
    try:
        token = app.installation_token(
            delivery.installation, approved.repository_id, Scope.ACTIONS_READ
        )
        raw = _stream(app, token, repository, delivery)
    except GitHubRefusedError as error:
        return _record(ledger, delivery, FetchCode.REFUSED, str(error), status=error.status)
    except _NotTheStreamError as error:
        return _record(ledger, delivery, error.code, error.reason)
    stream_sha256 = hashlib.sha256(raw).hexdigest()
    _write_durably(stores.stream(stream_sha256), raw)
    got = capture_incident(
        raw, repository=f"https://github.com/{repository}", revision=delivery.sha
    )
    if got.incident is None:
        return _record(
            ledger, delivery, FetchCode(got.code.value), got.reason, stream_sha256=stream_sha256
        )
    digest = got.incident.digest()
    _write_durably(stores.incident(digest), canonical(got.incident))
    return _record(
        ledger,
        delivery,
        FetchCode.CAPTURED,
        got.reason,
        stream_sha256=stream_sha256,
        incident_digest=digest,
    )


def canonical(incident: IncidentManifest) -> bytes:
    """The incident in the form its digest is taken over, so the file's SHA-256 is its digest."""
    return json.dumps(
        incident.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()


def _stream(app: GitHubApp, token: str, repository: str, delivery: Delivery) -> bytes:
    run_id = delivery.workflow_run_id
    assert run_id is not None  # noqa: S101 - a recorded delivery names its run
    artifacts = [a for a in app.run_artifacts(token, repository, run_id) if not a.expired]
    if not artifacts:
        raise _NotTheStreamError(
            FetchCode.NO_ARTIFACT, f"run {run_id} kept no unexpired orderwitness-events artifact"
        )
    if len(artifacts) > 1:
        raise _NotTheStreamError(
            FetchCode.AMBIGUOUS, f"run {run_id} kept {len(artifacts)} orderwitness-events artifacts"
        )
    (artifact,) = artifacts
    run = artifact.workflow_run
    expected = (run_id, delivery.repository_id, delivery.sha)
    if run is None or (run.id, run.repository_id, run.head_sha) != expected:
        said = "no run" if run is None else f"run {run.id} of repository {run.repository_id}"
        commit = "" if run is None else f" at {run.head_sha[:12]}"
        raise _NotTheStreamError(
            FetchCode.WRONG_RUN,
            f"artifact {artifact.id} names {said}{commit}, not the delivery's run",
        )
    if artifact.size_in_bytes > MAX_ARCHIVE_BYTES:
        raise _NotTheStreamError(
            FetchCode.TOO_LARGE,
            f"artifact {artifact.id} declares {artifact.size_in_bytes} bytes,"
            f" over {MAX_ARCHIVE_BYTES}",
        )
    archive = app.download(token, repository, artifact.id, MAX_ARCHIVE_BYTES)
    if len(archive) > MAX_ARCHIVE_BYTES:
        raise _NotTheStreamError(
            FetchCode.TOO_LARGE, f"artifact {artifact.id}'s download is over {MAX_ARCHIVE_BYTES}"
        )
    return _open(archive)


def _open(archive: bytes) -> bytes:
    """The one stream in the archive, read in memory and never extracted to disk."""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as opened:
            members = opened.infolist()
            if len(members) != 1 or members[0].filename != STREAM_FILE or members[0].is_dir():
                raise _NotTheStreamError(
                    FetchCode.BAD_ARCHIVE,
                    f"the archive holds {len(members)} entries, not exactly {STREAM_FILE}",
                )
            (member,) = members
            if member.file_size > MAX_CAPTURED_BYTES:
                raise _NotTheStreamError(
                    FetchCode.TOO_LARGE,
                    f"{STREAM_FILE} declares {member.file_size} bytes, over {MAX_CAPTURED_BYTES}",
                )
            with opened.open(member) as stream:
                data = stream.read(MAX_CAPTURED_BYTES + 1)
    except _NotTheStreamError:
        raise
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError) as error:
        raise _NotTheStreamError(
            FetchCode.BAD_ARCHIVE, f"the archive cannot be read: {error}"
        ) from error
    if len(data) > MAX_CAPTURED_BYTES:
        raise _NotTheStreamError(
            FetchCode.TOO_LARGE, f"{STREAM_FILE} holds more than {MAX_CAPTURED_BYTES} bytes"
        )
    return data


def _record(
    ledger: Ledger,
    delivery: Delivery,
    code: FetchCode,
    reason: str,
    *,
    status: int | None = None,
    stream_sha256: str | None = None,
    incident_digest: str | None = None,
) -> Fetch:
    if len(reason) > DELIVERY_REASON_MAX:
        reason = reason[: DELIVERY_REASON_MAX - 1] + "…"
    stored, _ = ledger.record_fetch(
        Fetch(
            installation=delivery.installation,
            delivery_id=delivery.delivery_id,
            fetched_ms=0,
            code=code,
            reason=reason,
            status=status,
            stream_sha256=stream_sha256,
            incident_digest=incident_digest,
        )
    )
    return stored


def _write_durably(target: Path, content: bytes) -> None:
    """Write a content-addressed file once; a file already there holds the same bytes."""
    if target.is_file():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    with temporary.open("wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(target)
    directory = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
