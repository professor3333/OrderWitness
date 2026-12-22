"""Fetches of a recorded delivery's stream: one per delivery, never changed (ADR 0034)."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.ledger import schema
from orderwitness.ledger.errors import LedgerError
from orderwitness.ledger.records import NOT_READ, Fetch, FetchCode, IntakeCode
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import START_MS, FakeClock, as_version
from tests.unit.ledger.test_deliveries import FIRST, SECOND, delivery
from tests.unit.ledger.test_store import raw

THIRD = "72d3162e-cc78-11e3-81ab-4c9367dc0960"
STREAM = "5" * 64
INCIDENT = "1" * 64


def fetch(delivery_id: str = FIRST, **changes: Any) -> Fetch:
    fields: dict[str, Any] = {
        "installation": 7,
        "delivery_id": delivery_id,
        "fetched_ms": 0,
        "code": FetchCode.CAPTURED,
        "reason": "tests/t.py::test_v failed in call",
        "stream_sha256": STREAM,
        "incident_digest": INCIDENT,
    }
    return Fetch(**(fields | changes))


def refused(delivery_id: str = FIRST) -> Fetch:
    return fetch(
        delivery_id,
        code=FetchCode.REFUSED,
        reason="GitHub answered 404 to the artifact list",
        status=404,
        stream_sha256=None,
        incident_digest=None,
    )


def test_a_delivery_is_fetched_once_and_the_first_record_stays(
    ledger: Ledger, clock: FakeClock
) -> None:
    ledger.record_delivery(delivery())
    clock.advance(5_000)
    stored, new = ledger.record_fetch(fetch())
    assert new
    assert stored == fetch(fetched_ms=START_MS + 5_000)
    again, new = ledger.record_fetch(refused())
    assert (again, new) == (stored, False)
    assert ledger.fetch(7, FIRST) == stored
    assert ledger.fetches() == (stored,)


def test_only_recorded_deliveries_wait_to_be_fetched(ledger: Ledger, clock: FakeClock) -> None:
    ledger.record_delivery(delivery())
    ledger.record_delivery(delivery(SECOND, code=IntakeCode.NOT_A_FAILURE, reason="passed"))
    clock.advance(1)
    ledger.record_delivery(delivery(THIRD, workflow_run_id=6))
    assert [d.delivery_id for d in ledger.unfetched()] == [FIRST, THIRD]
    ledger.record_fetch(refused(THIRD))
    assert [d.delivery_id for d in ledger.unfetched()] == [FIRST]


@pytest.mark.parametrize("delivery_id", [SECOND, THIRD])
def test_a_delivery_that_was_not_recorded_cannot_be_fetched(
    ledger: Ledger, delivery_id: str
) -> None:
    ledger.record_delivery(delivery(SECOND, code=IntakeCode.NOT_A_FAILURE, reason="passed"))
    with pytest.raises(LedgerError, match="is not a recorded delivery"):
        ledger.record_fetch(refused(delivery_id))
    assert ledger.fetches() == ()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"incident_digest": None}, "incident digest exactly when it captured"),
        ({"stream_sha256": None}, "stream digest exactly when its stream was read"),
        ({"code": FetchCode.NO_FAILURE}, "incident digest exactly when it captured"),
        ({"status": 404}, "status code exactly when GitHub refused"),
        (
            {"code": FetchCode.REFUSED, "incident_digest": None, "status": 403},
            "stream digest exactly when its stream was read",
        ),
    ],
)
def test_a_fetch_carries_exactly_the_digests_its_code_implies(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        fetch(**changes)


def test_every_outcome_before_a_stream_was_read_has_no_stream() -> None:
    for code in NOT_READ:
        status = 403 if code is FetchCode.REFUSED else None
        made = fetch(code=code, stream_sha256=None, incident_digest=None, status=status)
        assert made.stream_sha256 is None


def test_a_fetch_is_never_changed_or_deleted(ledger: Ledger, ledger_path: Path) -> None:
    ledger.record_delivery(delivery())
    ledger.record_fetch(fetch())
    db = raw(ledger_path)
    with pytest.raises(sqlite3.IntegrityError, match="never changed"):
        db.execute("UPDATE fetches SET reason = 'other'")
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        db.execute("DELETE FROM fetches")
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.execute(
            "INSERT INTO fetches (installation, delivery_id, fetched_ms, code, reason)"
            " VALUES (7, ?, 0, 'captured', 'x')",
            (SECOND,),
        )


def test_a_version_3_ledger_opens_with_the_table_added_and_reads_without(
    ledger_path: Path, clock: FakeClock
) -> None:
    with Ledger.open(ledger_path, clock=clock) as ledger:
        ledger.record_delivery(delivery())
    db = raw(ledger_path)
    as_version(db, 3)
    db.close()
    with Ledger.read(ledger_path, clock=clock) as reading:
        assert reading.fetches() == ()
        assert reading.fetch(7, FIRST) is None
        assert [d.delivery_id for d in reading.unfetched()] == [FIRST]
    with Ledger.open(ledger_path, clock=clock) as ledger:
        ledger.record_fetch(fetch())
    assert raw(ledger_path).execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
