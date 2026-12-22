"""Webhook deliveries in the ledger: stored once with their answer, never changed (ADR 0031)."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.ledger import schema
from orderwitness.ledger.errors import DeliveryConflictError
from orderwitness.ledger.records import UNSTORED, Delivery, DeliveryAnswer, IntakeCode
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import START_MS, FakeClock, as_version
from tests.unit.ledger.test_store import raw

FIRST = "72d3162e-cc78-11e3-81ab-4c9367dc0958"
SECOND = "72d3162e-cc78-11e3-81ab-4c9367dc0959"
BODY = "a" * 64
COLUMNS = "INSERT INTO deliveries (installation, delivery_id, received_ms, event, body_sha256, code"
UNSTORED_ROW = COLUMNS + ", reason) VALUES (7, ?, 0, 'e', ?, 'bad_signature', 'x')"
RECORDED_WITHOUT_RUN = COLUMNS + ", reason) VALUES (7, ?, 0, 'e', ?, 'recorded', 'x')"
SAME_ATTEMPT = (
    COLUMNS + ", reason, repository_id, sha, workflow_run_id, run_attempt)"
    " VALUES (7, ?, 0, 'e', ?, 'recorded', 'x', 11, ?, 5, 1)"
)


def delivery(delivery_id: str = FIRST, **changes: Any) -> Delivery:
    fields: dict[str, Any] = {
        "installation": 7,
        "delivery_id": delivery_id,
        "received_ms": 0,
        "event": "workflow_run",
        "body_sha256": BODY,
        "code": IntakeCode.RECORDED,
        "reason": "a failed run",
        "repository_id": 11,
        "sha": "c" * 40,
        "workflow_run_id": 5,
        "run_attempt": 1,
    }
    return Delivery(**(fields | changes))


def test_a_delivery_is_stored_once_with_the_time_the_ledger_received_it(
    ledger: Ledger, clock: FakeClock
) -> None:
    stored, new = ledger.record_delivery(delivery())
    assert new
    assert stored == delivery(received_ms=START_MS)
    assert stored.answer is DeliveryAnswer.RECORDED
    assert ledger.delivery(7, FIRST) == stored
    assert ledger.deliveries() == (stored,)


def test_a_repeated_delivery_gets_its_first_answer_and_writes_nothing(
    ledger: Ledger, clock: FakeClock
) -> None:
    first, _ = ledger.record_delivery(delivery())
    clock.advance(60_000)
    again, new = ledger.record_delivery(delivery(code=IntakeCode.NOT_A_FAILURE))
    assert (again, new) == (first, False)
    assert ledger.deliveries() == (first,)


def test_a_delivery_id_with_another_body_is_a_conflict(ledger: Ledger) -> None:
    ledger.record_delivery(delivery())
    with pytest.raises(DeliveryConflictError, match="another body"):
        ledger.record_delivery(delivery(body_sha256="b" * 64))
    assert len(ledger.deliveries()) == 1


def test_the_same_delivery_id_from_another_installation_is_another_delivery(
    ledger: Ledger,
) -> None:
    ledger.record_delivery(delivery(code=IntakeCode.PING, reason="ping"))
    _, new = ledger.record_delivery(delivery(installation=8, code=IntakeCode.PING, reason="ping"))
    assert new


def test_a_run_attempt_is_recorded_once_and_a_second_delivery_names_the_first(
    ledger: Ledger, clock: FakeClock
) -> None:
    ledger.record_delivery(delivery())
    clock.advance(1)
    second, new = ledger.record_delivery(delivery(SECOND, body_sha256="b" * 64))
    assert new
    assert second.code is IntakeCode.ALREADY_RECORDED
    assert second.answer is DeliveryAnswer.IGNORED
    assert second.reason == f"run 5 attempt 1 was recorded from delivery {FIRST}"
    retried = delivery(SECOND, body_sha256="c" * 64, run_attempt=2)
    with pytest.raises(DeliveryConflictError):
        ledger.record_delivery(retried)
    third, _ = ledger.record_delivery(
        delivery("72d3162e-cc78-11e3-81ab-4c9367dc095a", run_attempt=2)
    )
    assert third.code is IntakeCode.RECORDED


def test_ignored_and_refused_deliveries_are_stored_with_their_answer(ledger: Ledger) -> None:
    ignored, _ = ledger.record_delivery(
        delivery(code=IntakeCode.NOT_A_FAILURE, reason="the run succeeded")
    )
    refused, _ = ledger.record_delivery(
        delivery(SECOND, code=IntakeCode.FORK, reason="the head is in another repository")
    )
    assert [d.answer for d in ledger.deliveries()] == [
        DeliveryAnswer.IGNORED,
        DeliveryAnswer.REFUSED,
    ]
    assert (ignored.code, refused.code) == (IntakeCode.NOT_A_FAILURE, IntakeCode.FORK)


@pytest.mark.parametrize("code", sorted(UNSTORED))
def test_an_answer_given_before_storing_is_never_a_stored_delivery(code: IntakeCode) -> None:
    with pytest.raises(ValidationError, match="never stored"):
        delivery(code=code)


def test_a_recorded_delivery_names_its_run() -> None:
    with pytest.raises(ValidationError, match="names its repository"):
        delivery(sha=None)
    assert delivery(code=IntakeCode.PING, reason="ping", sha=None).sha is None


def test_the_database_keeps_deliveries_as_they_were_written(
    ledger: Ledger, ledger_path: Path
) -> None:
    ledger.record_delivery(delivery())
    db = raw(ledger_path)
    with pytest.raises(sqlite3.IntegrityError, match="never changed"):
        db.execute("UPDATE deliveries SET code = 'ping'")
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        db.execute("DELETE FROM deliveries")
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.execute(UNSTORED_ROW, (SECOND, BODY))
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.execute(RECORDED_WITHOUT_RUN, (SECOND, BODY))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        db.execute(SAME_ATTEMPT, (SECOND, BODY, "c" * 40))


def test_a_version_2_ledger_opens_with_the_table_added_and_reads_without(
    ledger_path: Path, clock: FakeClock
) -> None:
    with Ledger.open(ledger_path, clock=clock):
        pass
    db = raw(ledger_path)
    as_version(db, 2)
    db.close()
    with Ledger.read(ledger_path, clock=clock) as reading:
        assert reading.deliveries() == ()
        assert reading.delivery(7, FIRST) is None
    with Ledger.open(ledger_path, clock=clock) as ledger:
        ledger.record_delivery(delivery())
    assert (
        raw(ledger_path).execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION == 3
    )
