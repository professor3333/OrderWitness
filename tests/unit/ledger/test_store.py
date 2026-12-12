"""Admission, reading, and the database's own refusals."""

import sqlite3
from pathlib import Path

import pytest

from orderwitness.ledger import schema
from orderwitness.ledger.budget import ZERO
from orderwitness.ledger.errors import AdmissionConflictError, LedgerError, UnknownRunError
from orderwitness.ledger.records import EventKind, RunPhase, digest, semantic_job_key
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import SMALL, START_MS, FakeClock, admission


def raw(path: Path) -> sqlite3.Connection:
    """A second connection that bypasses the Python layer, as a buggy writer would."""
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def test_a_new_ledger_uses_wal_and_records_its_schema_version(ledger_path: Path) -> None:
    with Ledger.open(ledger_path):
        pass
    connection = raw(ledger_path)
    assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert connection.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION


def test_a_ledger_from_another_schema_version_is_refused(ledger_path: Path) -> None:
    with Ledger.open(ledger_path):
        pass
    raw(ledger_path).execute("PRAGMA user_version = 99")
    with pytest.raises(LedgerError, match="unsupported ledger schema 99"):
        Ledger.open(ledger_path)


def test_admission_fixes_the_deadline_as_absolute_time(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    assert run.phase is RunPhase.QUEUED
    assert run.verdict is None
    assert run.fence == 0
    assert run.admitted_ms == START_MS
    assert run.deadline_ms == START_MS + SMALL.deadline_ms
    assert run.search_deadline_ms == run.deadline_ms - SMALL.verifier_reserve_ms
    assert run.limits == SMALL.limits
    assert run.spent == ZERO
    assert run.reserved == ZERO
    assert run.remaining == SMALL.limits


def test_admitting_the_same_job_again_returns_the_saved_run(
    ledger: Ledger, clock: FakeClock
) -> None:
    first = ledger.admit(admission())
    clock.advance(5_000)
    again = ledger.admit(admission())
    assert again == first
    assert len(ledger.runs()) == 1
    assert [e.kind for e in ledger.events(first.run_id)] == [EventKind.ADMITTED]


def test_a_job_key_bound_to_other_inputs_is_a_conflict(ledger: Ledger) -> None:
    ledger.admit(admission())
    with pytest.raises(AdmissionConflictError, match="source_sha"):
        ledger.admit(admission(source_sha="0000000"))


def test_the_same_job_key_under_another_tenant_is_another_run(ledger: Ledger) -> None:
    first = ledger.admit(admission())
    second = ledger.admit(admission(tenant="other"))
    assert first.run_id != second.run_id


def test_the_semantic_job_key_depends_on_every_part() -> None:
    parts = {"repository": "r", "sha": "s", "incident_digest": "i", "policy": "p"}
    key = semantic_job_key(**parts)
    assert key == semantic_job_key(**parts)
    for name in parts:
        assert semantic_job_key(**{**parts, name: "changed"}) != key


def test_the_admitted_event_records_the_binding_and_its_digest(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    (event,) = ledger.events(run.run_id)
    assert (event.seq, event.fence, event.attempt_key) == (1, 0, None)
    assert event.payload_digest == digest(event.payload)
    data = event.data()
    assert data["source_sha"] == "886d7de"
    assert data["deadline_ms"] == run.deadline_ms


def test_an_unknown_run_is_a_typed_error(ledger: Ledger) -> None:
    with pytest.raises(UnknownRunError):
        ledger.run("r0000")
    with pytest.raises(UnknownRunError):
        ledger.events("r0000")


def test_the_ledger_survives_reopening(ledger_path: Path, clock: FakeClock) -> None:
    with Ledger.open(ledger_path, clock=clock) as first:
        run = first.admit(admission())
    with Ledger.open(ledger_path, clock=clock) as second:
        assert second.run(run.run_id) == run


# The database's own refusals, reached by bypassing the Python layer.


def test_the_database_refuses_spending_past_a_limit(ledger: Ledger, ledger_path: Path) -> None:
    run = ledger.admit(admission())
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        raw(ledger_path).execute(
            "UPDATE runs SET spent_executions = limit_executions + 1 WHERE id = ?", (run.run_id,)
        )


def test_the_database_refuses_to_lower_spending(ledger: Ledger, ledger_path: Path) -> None:
    run = ledger.admit(admission())
    db = raw(ledger_path)
    db.execute("UPDATE runs SET spent_executions = 2 WHERE id = ?", (run.run_id,))
    with pytest.raises(sqlite3.IntegrityError, match="spending never decreases"):
        db.execute("UPDATE runs SET spent_executions = 0 WHERE id = ?", (run.run_id,))


@pytest.mark.parametrize(
    "assignment",
    ["deadline_ms = deadline_ms + 1", "limit_executions = 99", "source_sha = 'other'"],
)
def test_the_database_refuses_to_rebind_a_run(
    ledger: Ledger, ledger_path: Path, assignment: str
) -> None:
    run = ledger.admit(admission())
    with pytest.raises(sqlite3.IntegrityError, match="bound to its inputs"):
        raw(ledger_path).execute(f"UPDATE runs SET {assignment} WHERE id = ?", (run.run_id,))  # noqa: S608


def test_the_database_keeps_runs_and_events(ledger: Ledger, ledger_path: Path) -> None:
    run = ledger.admit(admission())
    db = raw(ledger_path)
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        db.execute("DELETE FROM runs WHERE id = ?", (run.run_id,))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("DELETE FROM events WHERE run_id = ?", (run.run_id,))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE events SET payload = '{}' WHERE run_id = ?", (run.run_id,))


@pytest.mark.parametrize("seq", [1, 3])
def test_the_database_refuses_a_gap_or_a_reused_sequence_number(
    ledger: Ledger, ledger_path: Path, seq: int
) -> None:
    run = ledger.admit(admission())
    with pytest.raises(sqlite3.IntegrityError):
        raw(ledger_path).execute(
            "INSERT INTO events (run_id, seq, kind, fence, payload, payload_digest, at_ms)"
            " VALUES (?, ?, 'admitted', 0, '{}', 'x', 0)",
            (run.run_id, seq),
        )
