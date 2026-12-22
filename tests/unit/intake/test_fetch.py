"""Fetching a recorded delivery's stream: checked against the delivery, bounded, recorded once."""

import hashlib
import io
import json
import zipfile
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness.intake import fetch as fetching
from orderwitness.intake.capture import CaptureCode
from orderwitness.intake.fetch import SkippedError, Stores, fetch_delivery
from orderwitness.intake.github import API, GitHubApp, GitHubUnavailableError, HttpResponse
from orderwitness.intake.webhook import Allowlist
from orderwitness.ledger.records import DELIVERY_REASON_MAX, FetchCode
from orderwitness.ledger.store import Ledger
from orderwitness.models.incident import IncidentManifest, Provenance
from tests.unit.intake.test_capture import A, V, fails, passes, run
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_deliveries import FIRST, delivery

SHA = "c" * 40
STORAGE = "https://storage.example/blob?sig=1"
ALLOWED = Allowlist.model_validate_json(
    json.dumps({"installations": [{"id": 7, "repository_id": 11, "repository": "owner/project"}]})
)


def archive(*members: tuple[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as made:
        for name, content in members:
            made.writestr(name, content)
    return buffer.getvalue()


STREAM = run(passes(A), fails(V))


def listed(*artifacts: dict[str, Any]) -> dict[str, Any]:
    return {"total_count": len(artifacts), "artifacts": list(artifacts)}


def artifact(number: int = 3, *, size: int = 900, expired: bool = False, **run: Any) -> Any:
    return {
        "id": number,
        "name": "orderwitness-events",
        "size_in_bytes": size,
        "expired": expired,
        "workflow_run": {"id": 5, "repository_id": 11, "head_sha": SHA} | run,
    }


@dataclass
class GitHub:
    """Answers the App's four requests by URL; ``answers`` overrides any of them."""

    artifacts: Any = field(default_factory=lambda: listed(artifact()))
    zip: bytes = field(default_factory=lambda: archive(("ow-events.jsonl", STREAM)))
    answers: dict[str, HttpResponse] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)

    def __call__(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
    ) -> HttpResponse:
        self.asked.append(url)
        routes: dict[str, Callable[[], HttpResponse]] = {
            "token": lambda: HttpResponse(201, {}, json.dumps({"token": "ghs_t"}).encode()),
            "artifacts": lambda: HttpResponse(200, {}, json.dumps(self.artifacts).encode()),
            "zip": lambda: HttpResponse(302, {"location": STORAGE}, b""),
            "storage": lambda: HttpResponse(200, {}, self.zip[: limit + 1]),
        }
        route = (
            "storage"
            if url == STORAGE
            else "token"
            if url.endswith("/access_tokens")
            else "zip"
            if url.endswith("/zip")
            else "artifacts"
        )
        return self.answers.get(route) or routes[route]()


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger.open(tmp_path / "ledger.db", clock=FakeClock()) as opened:
        opened.record_delivery(delivery(sha=SHA))
        yield opened


@dataclass
class Fetching:
    ledger: Ledger
    stores: Stores
    github: GitHub
    key: rsa.RSAPrivateKey

    def __call__(self) -> Any:
        app = GitHubApp("Iv23li", self.key, transport=self.github, api=API, clock=lambda: 1e9)
        (waiting,) = self.ledger.unfetched() or (self.ledger.delivery(7, FIRST),)
        assert waiting is not None
        return fetch_delivery(self.ledger, waiting, app=app, allowlist=ALLOWED, stores=self.stores)


@pytest.fixture
def fetch(ledger: Ledger, tmp_path: Path, key: rsa.RSAPrivateKey) -> Fetching:
    return Fetching(ledger, Stores.beside(tmp_path / "ledger.db"), GitHub(), key)


def test_a_failed_run_s_stream_is_fetched_and_captured_once(fetch: Fetching) -> None:
    got = fetch()
    assert got.code is FetchCode.CAPTURED
    stream = fetch.stores.stream(got.stream_sha256)
    assert stream.read_bytes() == STREAM
    assert hashlib.sha256(STREAM).hexdigest() == got.stream_sha256
    stored = fetch.stores.incident(got.incident_digest).read_bytes()
    assert hashlib.sha256(stored).hexdigest() == got.incident_digest
    incident = IncidentManifest.model_validate_json(stored)
    assert incident.repository == "https://github.com/owner/project"
    assert incident.revision == SHA
    assert incident.provenance is Provenance.CAPTURED
    assert incident.order == (A, V)
    assert fetch.ledger.unfetched() == ()
    asked = len(fetch.github.asked)
    assert fetch() == got
    assert len(fetch.github.asked) == asked


def test_a_stream_without_an_incident_is_kept_with_its_reason(fetch: Fetching) -> None:
    fetch.github.zip = archive(("ow-events.jsonl", run(passes(A), passes(V))))
    got = fetch()
    assert (got.code, got.reason) == (FetchCode.NO_FAILURE, "2 tests ran and none failed")
    assert got.incident_digest is None
    assert fetch.stores.stream(got.stream_sha256).is_file()
    assert not fetch.stores.incidents.exists()


@pytest.mark.parametrize(
    ("artifacts", "code", "reason"),
    [
        (listed(), FetchCode.NO_ARTIFACT, "run 5 kept no unexpired orderwitness-events artifact"),
        (
            listed(artifact(expired=True)),
            FetchCode.NO_ARTIFACT,
            "run 5 kept no unexpired orderwitness-events artifact",
        ),
        (
            listed(artifact(3), artifact(4)),
            FetchCode.AMBIGUOUS,
            "run 5 kept 2 orderwitness-events artifacts",
        ),
        (
            listed(artifact(head_sha="d" * 40)),
            FetchCode.WRONG_RUN,
            "artifact 3 names run 5 of repository 11 at dddddddddddd, not the delivery's run",
        ),
        (
            listed(artifact(repository_id=12)),
            FetchCode.WRONG_RUN,
            "artifact 3 names run 5 of repository 12 at cccccccccccc, not the delivery's run",
        ),
        (
            listed(artifact(id=6)),
            FetchCode.WRONG_RUN,
            "artifact 3 names run 6 of repository 11 at cccccccccccc, not the delivery's run",
        ),
        (
            listed(artifact(size=fetching.MAX_ARCHIVE_BYTES + 1)),
            FetchCode.TOO_LARGE,
            f"artifact 3 declares {fetching.MAX_ARCHIVE_BYTES + 1} bytes,"
            f" over {fetching.MAX_ARCHIVE_BYTES}",
        ),
    ],
)
def test_an_artifact_that_is_not_the_delivery_s_stream_is_not_downloaded(
    fetch: Fetching, artifacts: Any, code: FetchCode, reason: str
) -> None:
    fetch.github.artifacts = artifacts
    got = fetch()
    assert (got.code, got.reason, got.stream_sha256) == (code, reason, None)
    assert not any(url == STORAGE or url.endswith("/zip") for url in fetch.github.asked)


@pytest.mark.parametrize(
    ("zip_bytes", "code", "reason"),
    [
        (b"not a zip", FetchCode.BAD_ARCHIVE, "the archive cannot be read: "),
        (
            archive(("ow-events.jsonl", STREAM), ("extra.txt", b"x")),
            FetchCode.BAD_ARCHIVE,
            "the archive holds 2 entries, not exactly ow-events.jsonl",
        ),
        (
            archive(("../ow-events.jsonl", STREAM)),
            FetchCode.BAD_ARCHIVE,
            "the archive holds 1 entries, not exactly ow-events.jsonl",
        ),
    ],
)
def test_an_archive_that_is_not_one_stream_is_refused(
    fetch: Fetching, zip_bytes: bytes, code: FetchCode, reason: str
) -> None:
    fetch.github.zip = zip_bytes
    got = fetch()
    assert got.code is code
    assert got.reason.startswith(reason)
    assert not fetch.stores.streams.exists()


def test_a_stream_over_the_bound_is_refused_by_size_before_and_after_reading(
    fetch: Fetching, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetching, "MAX_CAPTURED_BYTES", len(STREAM) - 1)
    got = fetch()
    assert got.code is FetchCode.TOO_LARGE
    assert got.reason == f"ow-events.jsonl declares {len(STREAM)} bytes, over {len(STREAM) - 1}"


def test_a_download_larger_than_its_declared_size_is_refused_at_the_bound(
    fetch: Fetching, monkeypatch: pytest.MonkeyPatch
) -> None:
    fetch.github.artifacts = listed(artifact(size=10))
    monkeypatch.setattr(fetching, "MAX_ARCHIVE_BYTES", len(fetch.github.zip) - 1)
    got = fetch()
    assert got.code is FetchCode.TOO_LARGE
    assert got.reason == f"artifact 3's download is over {len(fetch.github.zip) - 1}"


def test_a_refusal_is_recorded_with_github_s_status(fetch: Fetching) -> None:
    fetch.github.answers["artifacts"] = HttpResponse(404, {}, b"{}")
    got = fetch()
    assert (got.code, got.status, got.reason) == (
        FetchCode.REFUSED,
        404,
        "GitHub answered 404 to the artifact list",
    )


def test_an_outage_records_nothing_so_a_later_fetch_tries_again(fetch: Fetching) -> None:
    fetch.github.answers["token"] = HttpResponse(502, {}, b"")
    with pytest.raises(GitHubUnavailableError):
        fetch()
    assert fetch.ledger.fetches() == ()
    del fetch.github.answers["token"]
    assert fetch().code is FetchCode.CAPTURED


def test_a_delivery_the_allowlist_no_longer_covers_is_skipped(fetch: Fetching) -> None:
    other = Allowlist.model_validate_json(
        json.dumps({"installations": [{"id": 7, "repository_id": 12, "repository": "owner/other"}]})
    )
    (waiting,) = fetch.ledger.unfetched()
    app = GitHubApp("Iv23li", fetch.key, transport=fetch.github)
    with pytest.raises(SkippedError, match="no longer reports on repository 11"):
        fetch_delivery(fetch.ledger, waiting, app=app, allowlist=other, stores=fetch.stores)
    assert fetch.github.asked == []
    assert fetch.ledger.fetches() == ()


def test_a_long_reason_is_cut_to_what_the_ledger_keeps(fetch: Fetching) -> None:
    long_name = "tests/test_" + "n" * 400 + ".py::test_v"
    fetch.github.zip = archive(("ow-events.jsonl", run(fails(long_name), passes(A))))
    got = fetch()
    assert got.code is FetchCode.FIRST_TEST
    assert len(got.reason) == DELIVERY_REASON_MAX
    assert got.reason.endswith("…")


def test_every_capture_code_is_a_fetch_code() -> None:
    assert {code.value for code in CaptureCode} <= {code.value for code in FetchCode}
