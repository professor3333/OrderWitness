"""Webhook intake: the body is checked before it is parsed, and every signed answer is stored."""

import json
import os
import secrets
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from orderwitness.intake.webhook import (
    MAX_BODY_BYTES,
    STATUS,
    Allowlist,
    Answer,
    Installation,
    IntakeConfigError,
    load_secret,
    receive,
    signature_of,
)
from orderwitness.ledger.records import DeliveryAnswer, IntakeCode
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import START_MS, FakeClock

INSTALLATION, REPOSITORY, FORK = 41, 9001, 9002
DELIVERY = "f0e1d2c3-b4a5-4697-8899-aabbccddeeff"
OTHER_DELIVERY = "f0e1d2c3-b4a5-4697-8899-aabbccddee00"
SHA = "0123456789abcdef0123456789abcdef01234567"
ALLOWED = Allowlist(
    installations=(
        Installation(id=INSTALLATION, repository_id=REPOSITORY, repository="owner/project"),
    )
)


def payload(**changes: Any) -> dict[str, Any]:
    """A completed, failed ``workflow_run`` delivery, written for these tests."""
    run: dict[str, Any] = {
        "id": 77,
        "run_attempt": 1,
        "head_sha": SHA,
        "status": "completed",
        "conclusion": "failure",
        "repository": {"id": REPOSITORY, "full_name": "owner/project"},
        "head_repository": {"id": REPOSITORY, "full_name": "owner/project"},
    }
    run |= changes.pop("run", {})
    body: dict[str, Any] = {
        "action": "completed",
        "workflow_run": run,
        "repository": {"id": REPOSITORY, "full_name": "owner/project"},
        "installation": {"id": INSTALLATION},
    }
    return body | changes


@pytest.fixture
def secret() -> bytes:
    return secrets.token_hex(32).encode()


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger.open(tmp_path / "ledger.db", clock=FakeClock()) as opened:
        yield opened


def send(
    ledger: Ledger,
    secret: bytes,
    body: bytes | dict[str, Any],
    *,
    event: str = "workflow_run",
    delivery: str = DELIVERY,
    signed_with: bytes | None = None,
    allowlist: Allowlist = ALLOWED,
    **headers: str,
) -> Answer:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    sent = {
        "X-GitHub-Event": event,
        "X-GitHub-Delivery": delivery,
        "X-Hub-Signature-256": signature_of(signed_with or secret, raw),
    } | {name.replace("_", "-"): value for name, value in headers.items()}
    return receive(ledger, sent, raw, secret=secret, allowlist=allowlist)


def test_a_failed_run_of_the_approved_repository_is_recorded(ledger: Ledger, secret: bytes) -> None:
    answer = send(ledger, secret, payload())
    assert (answer.code, answer.answer, answer.status, answer.repeated) == (
        IntakeCode.RECORDED,
        DeliveryAnswer.RECORDED,
        202,
        False,
    )
    assert answer.delivery is not None
    stored = answer.delivery
    assert (stored.installation, stored.delivery_id, stored.received_ms) == (
        INSTALLATION,
        DELIVERY,
        START_MS,
    )
    assert (stored.repository_id, stored.sha, stored.workflow_run_id, stored.run_attempt) == (
        REPOSITORY,
        SHA,
        77,
        1,
    )
    assert ledger.deliveries() == (stored,)


def test_a_redelivery_gets_the_first_answer_even_after_the_allowlist_changed(
    ledger: Ledger, secret: bytes
) -> None:
    first = send(ledger, secret, payload())
    other = Allowlist(installations=(Installation(id=1, repository_id=2, repository="a/b"),))
    again = send(ledger, secret, payload(), allowlist=other)
    assert again.repeated
    assert (again.code, again.delivery) == (first.code, first.delivery)
    assert len(ledger.deliveries()) == 1


def test_a_known_delivery_id_with_another_body_is_a_conflict_and_changes_nothing(
    ledger: Ledger, secret: bytes
) -> None:
    send(ledger, secret, payload())
    answer = send(ledger, secret, payload(run={"run_attempt": 2}))
    assert (answer.code, answer.status, answer.delivery) == (IntakeCode.CONFLICT, 409, None)
    assert len(ledger.deliveries()) == 1


def test_another_delivery_of_a_recorded_attempt_is_ignored_and_names_the_first(
    ledger: Ledger, secret: bytes
) -> None:
    send(ledger, secret, payload())
    answer = send(ledger, secret, payload(sender={"id": 3}), delivery=OTHER_DELIVERY)
    assert (answer.code, answer.status) == (IntakeCode.ALREADY_RECORDED, 200)
    assert DELIVERY in answer.reason
    rerun = send(
        ledger, secret, payload(run={"run_attempt": 2}), delivery=OTHER_DELIVERY[:-2] + "11"
    )
    assert rerun.code is IntakeCode.RECORDED


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"signed_with": b"another secret"}, IntakeCode.BAD_SIGNATURE),
        ({"X_Hub_Signature_256": "sha1=" + "0" * 40}, IntakeCode.BAD_SIGNATURE),
        ({"X_Hub_Signature_256": "sha256=" + "0" * 64}, IntakeCode.BAD_SIGNATURE),
        ({"X_Hub_Signature_256": ""}, IntakeCode.BAD_SIGNATURE),
        ({"delivery": "not-a-guid"}, IntakeCode.BAD_DELIVERY_ID),
        ({"event": "Workflow Run"}, IntakeCode.MISSING_HEADER),
    ],
)
def test_a_delivery_that_fails_its_headers_or_signature_is_refused_and_not_stored(
    ledger: Ledger, secret: bytes, change: dict[str, Any], code: IntakeCode
) -> None:
    answer = send(ledger, secret, payload(), **change)
    assert (answer.code, answer.answer, answer.delivery) == (code, DeliveryAnswer.REFUSED, None)
    assert ledger.deliveries() == ()


def test_a_missing_header_is_named_and_nothing_is_stored(ledger: Ledger, secret: bytes) -> None:
    raw = json.dumps(payload()).encode()
    headers = {"X-GitHub-Event": "workflow_run", "X-Hub-Signature-256": signature_of(secret, raw)}
    answer = receive(ledger, headers, raw, secret=secret, allowlist=ALLOWED)
    assert (answer.code, answer.reason) == (
        IntakeCode.MISSING_HEADER,
        "no x-github-delivery header",
    )
    assert ledger.deliveries() == ()


def test_header_names_match_in_any_case(ledger: Ledger, secret: bytes) -> None:
    raw = json.dumps(payload()).encode()
    headers = {
        "x-github-event": "workflow_run",
        "X-GITHUB-DELIVERY": DELIVERY,
        "x-hub-signature-256": signature_of(secret, raw),
    }
    assert (
        receive(ledger, headers, raw, secret=secret, allowlist=ALLOWED).code is IntakeCode.RECORDED
    )


def test_an_oversized_body_is_refused_before_its_signature_is_computed(
    ledger: Ledger, secret: bytes
) -> None:
    answer = send(ledger, secret, b" " * (MAX_BODY_BYTES + 1))
    assert (answer.code, answer.status) == (IntakeCode.TOO_LARGE, 413)
    assert ledger.deliveries() == ()


@pytest.mark.parametrize("body", [b"not json", b"[1, 2]", b"\xff\xfe", b'{"action": "completed"}'])
def test_a_signed_body_that_is_not_an_object_naming_an_installation_is_refused_unstored(
    ledger: Ledger, secret: bytes, body: bytes
) -> None:
    answer = send(ledger, secret, body)
    assert (answer.code, answer.status, answer.delivery) == (IntakeCode.MALFORMED, 400, None)
    assert ledger.deliveries() == ()


def test_a_ping_is_ignored_and_stored_only_when_it_names_an_installation(
    ledger: Ledger, secret: bytes
) -> None:
    app_ping = send(ledger, secret, {"zen": "Keep it simple.", "hook_id": 5}, event="ping")
    assert (app_ping.code, app_ping.status, app_ping.delivery) == (IntakeCode.PING, 200, None)
    named = send(
        ledger, secret, {"installation": {"id": 999}}, event="ping", delivery=OTHER_DELIVERY
    )
    assert named.code is IntakeCode.PING
    assert named.delivery is not None
    assert named.delivery.installation == 999


@pytest.mark.parametrize(
    ("event", "body"),
    [
        # As GitHub sent them to a real App that subscribed only to workflow_run.
        (
            "check_suite",
            {
                "action": "requested",
                "installation": {"id": INSTALLATION},
                "repository": {"id": REPOSITORY},
            },
        ),
        (
            "installation",
            {"action": "created", "installation": {"id": INSTALLATION}, "repositories": []},
        ),
        ("push", payload()),
    ],
)
def test_an_event_github_sends_unasked_is_ignored_and_stored(
    ledger: Ledger, secret: bytes, event: str, body: dict[str, Any]
) -> None:
    answer = send(ledger, secret, body, event=event)
    assert (answer.code, answer.status) == (IntakeCode.UNSUPPORTED_EVENT, 200)
    assert answer.code.answer is DeliveryAnswer.IGNORED
    assert answer.delivery is not None
    assert answer.delivery.reason == f"intake takes only workflow_run, not {event}"
    assert [d.event for d in ledger.deliveries()] == [event]


def test_an_unasked_event_from_another_installation_is_still_refused(
    ledger: Ledger, secret: bytes
) -> None:
    body = {"action": "requested", "installation": {"id": 5}, "repository": {"id": REPOSITORY}}
    answer = send(ledger, secret, body, event="check_suite")
    assert (answer.code, answer.status) == (IntakeCode.NOT_ALLOWED, 403)


@pytest.mark.parametrize(
    ("body", "event", "code", "status"),
    [
        (payload(installation={"id": 5}), "workflow_run", IntakeCode.NOT_ALLOWED, 403),
        (payload(repository={"id": FORK}), "workflow_run", IntakeCode.WRONG_REPOSITORY, 403),
        (payload(run={"head_repository": {"id": FORK}}), "workflow_run", IntakeCode.FORK, 403),
        (
            payload(run={"repository": {"id": FORK}}),
            "workflow_run",
            IntakeCode.WRONG_REPOSITORY,
            403,
        ),
        (payload(run={"head_sha": SHA.upper()}), "workflow_run", IntakeCode.BAD_SHA, 400),
        (payload(run={"head_sha": SHA[:7]}), "workflow_run", IntakeCode.BAD_SHA, 400),
        (payload(workflow_run=None), "workflow_run", IntakeCode.MALFORMED, 400),
        (payload(run={"id": True}), "workflow_run", IntakeCode.MALFORMED, 400),
        (payload(run={"head_repository": None}), "workflow_run", IntakeCode.MALFORMED, 400),
    ],
)
def test_a_signed_delivery_intake_does_not_accept_is_refused_and_stored(
    ledger: Ledger,
    secret: bytes,
    body: dict[str, Any],
    event: str,
    code: IntakeCode,
    status: int,
) -> None:
    answer = send(ledger, secret, body, event=event)
    assert (answer.code, answer.answer, answer.status) == (code, DeliveryAnswer.REFUSED, status)
    assert answer.delivery is not None
    assert ledger.deliveries() == (answer.delivery,)
    assert answer.delivery.sha is None


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"action": "requested", "run": {"conclusion": None}}, "the run is requested"),
        ({"run": {"conclusion": "success"}}, "the run concluded success"),
        ({"run": {"conclusion": "cancelled"}}, "the run concluded cancelled"),
    ],
)
def test_a_run_that_did_not_fail_is_ignored(
    ledger: Ledger, secret: bytes, change: dict[str, Any], reason: str
) -> None:
    answer = send(ledger, secret, payload(**change))
    assert (answer.code, answer.answer, answer.reason) == (
        IntakeCode.NOT_A_FAILURE,
        DeliveryAnswer.IGNORED,
        reason,
    )
    assert answer.delivery is not None


def test_every_answer_has_a_status() -> None:
    assert set(STATUS) == set(IntakeCode)
    for code, status in STATUS.items():
        assert (status < 300) == (code.answer is not DeliveryAnswer.REFUSED)


def test_the_secret_comes_from_a_file_only_its_owner_may_read(tmp_path: Path) -> None:
    path = tmp_path / "secret"
    path.write_bytes(b"s3cret-value\n")
    os.chmod(path, 0o644)
    with pytest.raises(IntakeConfigError, match="only its owner"):
        load_secret(path)
    os.chmod(path, 0o600)
    assert load_secret(path) == b"s3cret-value"
    path.write_bytes(b"\n")
    with pytest.raises(IntakeConfigError, match="empty"):
        load_secret(path)
    with pytest.raises(IntakeConfigError, match="cannot be read"):
        load_secret(tmp_path / "missing")


def test_the_allowlist_names_each_installation_once(tmp_path: Path) -> None:
    path = tmp_path / "allowlist.json"
    one = {"id": 1, "repository_id": 2, "repository": "owner/name"}
    path.write_text(json.dumps({"installations": [one, one]}))
    with pytest.raises(IntakeConfigError, match="listed twice"):
        Allowlist.load(path)
    path.write_text(json.dumps({"installations": [one | {"repository": "not a name"}]}))
    with pytest.raises(IntakeConfigError):
        Allowlist.load(path)
    path.write_text(json.dumps({"installations": [one]}))
    assert Allowlist.load(path).approved(1) == Installation(
        id=1, repository_id=2, repository="owner/name"
    )
