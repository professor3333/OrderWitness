"""Judge a webhook delivery and store the answer before giving it (ADR 0031).

The body's size and signature are checked before it is parsed; nothing that fails them is
stored, since anyone could have sent it. Every delivery past them that names an installation
is stored with its answer, so a redelivery gets the same answer and every denial is audited.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self, TypeGuard

from pydantic import Field, model_validator

from orderwitness.ledger.errors import DeliveryConflictError
from orderwitness.ledger.records import (
    DELIVERY_ID_PATTERN,
    Delivery,
    DeliveryAnswer,
    IntakeCode,
)
from orderwitness.ledger.store import Ledger
from orderwitness.models.base import StrictModel

MAX_BODY_BYTES = 1 << 20
"""A larger body is refused unread. ``workflow_run`` deliveries are tens of kilobytes."""

EVENT = "x-github-event"
DELIVERY = "x-github-delivery"
SIGNATURE = "x-hub-signature-256"

STATUS: Mapping[IntakeCode, int] = {
    IntakeCode.RECORDED: 202,
    IntakeCode.PING: 200,
    IntakeCode.NOT_A_FAILURE: 200,
    IntakeCode.ALREADY_RECORDED: 200,
    IntakeCode.TOO_LARGE: 413,
    IntakeCode.MISSING_HEADER: 400,
    IntakeCode.BAD_DELIVERY_ID: 400,
    IntakeCode.BAD_SIGNATURE: 401,
    IntakeCode.MALFORMED: 400,
    IntakeCode.NOT_ALLOWED: 403,
    IntakeCode.WRONG_REPOSITORY: 403,
    IntakeCode.UNSUPPORTED_EVENT: 200,
    IntakeCode.FORK: 403,
    IntakeCode.BAD_SHA: 400,
    IntakeCode.CONFLICT: 409,
}
"""The HTTP status a listener gives each answer. GitHub needs nothing more."""

_EVENT_NAME = re.compile(r"^[a-z_]{1,64}$")
_DELIVERY_ID = re.compile(DELIVERY_ID_PATTERN)
_SIGNED = re.compile(r"^sha256=[0-9a-f]{64}$")
_SHA = re.compile(r"^[0-9a-f]{40}$")
_FULL_NAME = r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$"


class IntakeConfigError(ValueError):
    """The secret or the allowlist cannot be used, so intake does not start."""


class Installation(StrictModel):
    """One approved installation and the one repository it may report on."""

    id: int = Field(ge=1)
    repository_id: int = Field(ge=1)
    repository: str = Field(pattern=_FULL_NAME)
    """The repository's full name, for people: matching is by ``repository_id``."""


class Allowlist(StrictModel):
    """The installations intake accepts deliveries from (ADR 0031)."""

    installations: tuple[Installation, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _each_installation_once(self) -> Self:
        ids = [installation.id for installation in self.installations]
        if len(ids) != len(set(ids)):
            raise ValueError("an installation is listed twice")
        return self

    def approved(self, installation: int) -> Installation | None:
        return next((i for i in self.installations if i.id == installation), None)

    @classmethod
    def load(cls, path: Path) -> Allowlist:
        try:
            return cls.model_validate_json(path.read_bytes())
        except (OSError, ValueError) as error:
            raise IntakeConfigError(f"the allowlist {path} cannot be used: {error}") from error


def read_private(path: Path, what: str) -> bytes:
    """A credential file's bytes, refused unless it is a regular file only its owner may read."""
    try:
        mode = path.stat().st_mode
        content = path.read_bytes().strip()
    except OSError as error:
        raise IntakeConfigError(f"the {what} file {path} cannot be read: {error}") from error
    if not stat.S_ISREG(mode) or mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise IntakeConfigError(
            f"the {what} file {path} must be a regular file only its owner may read (chmod 600)"
        )
    if not content:
        raise IntakeConfigError(f"the {what} file {path} is empty")
    return content


def load_secret(path: Path) -> bytes:
    """The webhook secret, from a file only its owner may read. It is never printed or stored."""
    return read_private(path, "secret")


def signature_of(secret: bytes, body: bytes) -> str:
    """The ``X-Hub-Signature-256`` value GitHub sends for ``body``."""
    return "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Answer:
    """What intake answered, and the stored delivery when it was stored."""

    code: IntakeCode
    reason: str
    delivery: Delivery | None
    repeated: bool = False

    @property
    def answer(self) -> DeliveryAnswer:
        return self.code.answer

    @property
    def status(self) -> int:
        return STATUS[self.code]


class _MalformedError(ValueError):
    pass


def receive(
    ledger: Ledger,
    headers: Mapping[str, str],
    body: bytes,
    *,
    secret: bytes,
    allowlist: Allowlist,
) -> Answer:
    """Judge one delivery, store the answer when it may be stored, then give it."""
    judged = judge(headers, body, secret=secret, allowlist=allowlist)
    if isinstance(judged, Answer):
        return judged
    try:
        stored, new = ledger.record_delivery(judged)
    except DeliveryConflictError as error:
        return Answer(IntakeCode.CONFLICT, str(error), None)
    return Answer(stored.code, stored.reason, stored, repeated=not new)


def judge(
    headers: Mapping[str, str], body: bytes, *, secret: bytes, allowlist: Allowlist
) -> Answer | Delivery:
    """An answer that is never stored, or the delivery to store with its answer."""
    if len(body) > MAX_BODY_BYTES:
        return _unstored(IntakeCode.TOO_LARGE, f"the body is over {MAX_BODY_BYTES} bytes")
    named = {name.lower(): value for name, value in headers.items()}
    event, delivery_id, signature = (named.get(h) for h in (EVENT, DELIVERY, SIGNATURE))
    if event is None or delivery_id is None or signature is None:
        missing = [h for h in (EVENT, DELIVERY, SIGNATURE) if named.get(h) is None]
        return _unstored(IntakeCode.MISSING_HEADER, f"no {', '.join(missing)} header")
    if not _EVENT_NAME.match(event):
        return _unstored(IntakeCode.MISSING_HEADER, "the event header is not an event name")
    if not _DELIVERY_ID.match(delivery_id):
        return _unstored(IntakeCode.BAD_DELIVERY_ID, "the delivery ID is not a GUID")
    if not _SIGNED.match(signature) or not hmac.compare_digest(
        signature_of(secret, body), signature
    ):
        return _unstored(IntakeCode.BAD_SIGNATURE, "the signature does not match the body")
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        payload = None
    if not isinstance(payload, dict):
        return _unstored(IntakeCode.MALFORMED, "the body is not a JSON object")
    installation = _installation(payload)
    if installation is None:
        if event == "ping":
            return _unstored(IntakeCode.PING, "ping")
        return _unstored(IntakeCode.MALFORMED, "the body names no installation")
    try:
        code, reason, facts = _judge_payload(event, payload, installation, allowlist)
    except _MalformedError as error:
        code, reason, facts = IntakeCode.MALFORMED, str(error), {}
    return Delivery.model_validate(
        {
            "installation": installation,
            "delivery_id": delivery_id,
            "received_ms": 0,
            "event": event,
            "body_sha256": hashlib.sha256(body).hexdigest(),
            "code": code,
            "reason": reason,
            **facts,
        }
    )


def _judge_payload(
    event: str, payload: dict[str, Any], installation: int, allowlist: Allowlist
) -> tuple[IntakeCode, str, dict[str, Any]]:
    if event == "ping":
        return IntakeCode.PING, "ping", {}
    approved = allowlist.approved(installation)
    if approved is None:
        return IntakeCode.NOT_ALLOWED, f"installation {installation} is not on the allowlist", {}
    if event != "workflow_run":
        # GitHub sends an App some events it never subscribed to: check_suite to any App with Checks
        # permission, installation events to every App. They are judged before the repository,
        # which an installation event does not name, and ignored rather than marked failed.
        return IntakeCode.UNSUPPORTED_EVENT, f"intake takes only workflow_run, not {event}", {}
    repository = _integer(payload, "repository", "id")
    if repository != approved.repository_id:
        return (
            IntakeCode.WRONG_REPOSITORY,
            f"installation {installation} may report only on {approved.repository}",
            {"repository_id": repository},
        )
    run = payload.get("workflow_run")
    if not isinstance(run, dict):
        raise _MalformedError("the body has no workflow_run object")
    facts: dict[str, Any] = {
        "repository_id": repository,
        "workflow_run_id": _integer(run, "id"),
        "run_attempt": _integer(run, "run_attempt"),
    }
    action, conclusion = payload.get("action"), run.get("conclusion")
    if action != "completed" or conclusion != "failure":
        said = f"concluded {conclusion}" if action == "completed" else f"is {action}"
        return IntakeCode.NOT_A_FAILURE, f"the run {said}"[:80], facts
    if _integer(run, "repository", "id") != repository:
        return IntakeCode.WRONG_REPOSITORY, "the run is not in the delivery's repository", facts
    if _integer(run, "head_repository", "id") != repository:
        return IntakeCode.FORK, "the run's head is in another repository", facts
    sha = run.get("head_sha")
    if not isinstance(sha, str) or not _SHA.match(sha):
        return IntakeCode.BAD_SHA, "the head SHA is not 40 lowercase hexadecimal characters", facts
    return IntakeCode.RECORDED, f"run {facts['workflow_run_id']} failed", facts | {"sha": sha}


def _installation(payload: dict[str, Any]) -> int | None:
    found = payload.get("installation")
    value = found.get("id") if isinstance(found, dict) else None
    return value if _is_id(value) else None


def _integer(payload: dict[str, Any], *path: str) -> int:
    value: Any = payload
    for name in path:
        value = value.get(name) if isinstance(value, dict) else None
    if not _is_id(value):
        raise _MalformedError(f"the body has no {'.'.join(path)}")
    return value


def _is_id(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _unstored(code: IntakeCode, reason: str) -> Answer:
    return Answer(code, reason, None)


def describe_answer(answer: Answer) -> str:
    """One line for the owner: what was answered, never the secret or the body."""
    stored = answer.delivery
    named = f"delivery {stored.delivery_id}" if stored is not None else "a delivery"
    said = answer.answer.value
    if answer.code.value != said:
        said += f", {answer.code}"
    again = ", as first answered" if answer.repeated else ""
    kept = "" if stored is not None else "; nothing stored"
    return f"{named}: {said} ({answer.status}){again}: {answer.reason}{kept}"
