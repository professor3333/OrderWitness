"""Opening a ledger only to read it: nothing is created, upgraded or written."""

import hashlib
from pathlib import Path

import pytest

from orderwitness.ledger import schema
from orderwitness.ledger.errors import LedgerError
from orderwitness.ledger.records import RunPhase
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import FakeClock, admission
from tests.unit.ledger.test_store import raw


def a_run(path: Path, clock: FakeClock, *, cancelled: bool = False) -> str:
    with Ledger.open(path, clock=clock) as ledger:
        run = ledger.admit(admission())
        lease = ledger.claim(run.run_id, "worker-a", ttl_ms=60_000)
        ledger.advance(lease, RunPhase.PREPARING)
        if cancelled:
            ledger.request_cancel(run.run_id, reason="stop it")
    return run.run_id


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_reading_shows_what_the_ledger_holds_and_changes_no_file(
    ledger_path: Path, clock: FakeClock
) -> None:
    run_id = a_run(ledger_path, clock, cancelled=True)
    before = sha256(ledger_path)
    with Ledger.open(ledger_path, clock=clock) as opened:
        expected = (opened.runs(), opened.events(run_id), opened.cancellation(run_id))
    with Ledger.read(ledger_path, clock=clock) as reading:
        assert (reading.runs(), reading.events(run_id), reading.cancellation(run_id)) == expected
    assert sha256(ledger_path) == before
    assert sorted(p.name for p in ledger_path.parent.iterdir()) == ["ledger.db"]


def test_a_read_ledger_refuses_every_write(ledger_path: Path, clock: FakeClock) -> None:
    run_id = a_run(ledger_path, clock)
    with Ledger.read(ledger_path, clock=clock) as reading:
        with pytest.raises(LedgerError, match="opened only to read"):
            reading.request_cancel(run_id, reason="stop it")
        with pytest.raises(LedgerError, match="opened only to read"):
            reading.admit(admission("job-2"))
        assert reading.cancellation(run_id) is None


def test_reading_a_missing_file_creates_nothing(tmp_path: Path) -> None:
    missing = tmp_path / "nothing.db"
    with pytest.raises(LedgerError, match="there is no such file"):
        Ledger.read(missing)
    assert not missing.exists()


def test_a_file_that_is_not_a_ledger_is_refused(tmp_path: Path) -> None:
    other = tmp_path / "notes.db"
    other.write_text("not a database at all, only some words that are long enough to read\n" * 20)
    with pytest.raises(LedgerError, match="is not a ledger"):
        Ledger.read(other)
    empty = tmp_path / "empty.db"
    raw(empty).close()
    with pytest.raises(LedgerError, match="schema 0"):
        Ledger.read(empty)


def test_a_version_1_ledger_is_read_without_being_upgraded(
    ledger_path: Path, clock: FakeClock
) -> None:
    run_id = a_run(ledger_path, clock)
    db = raw(ledger_path)
    db.execute("DROP TABLE cancellations")
    db.execute("PRAGMA user_version = 1")
    db.close()
    with Ledger.read(ledger_path, clock=clock) as reading:
        assert reading.run(run_id).phase is RunPhase.PREPARING
        assert reading.cancellation(run_id) is None
    assert raw(ledger_path).execute("PRAGMA user_version").fetchone()[0] == 1


def test_a_newer_ledger_is_refused(ledger_path: Path, clock: FakeClock) -> None:
    a_run(ledger_path, clock)
    db = raw(ledger_path)
    db.execute(f"PRAGMA user_version = {schema.SCHEMA_VERSION + 1}")
    db.close()
    with pytest.raises(LedgerError, match=f"schema {schema.SCHEMA_VERSION + 1}"):
        Ledger.read(ledger_path)


def test_a_ledger_can_be_read_while_a_worker_writes_it(ledger_path: Path, clock: FakeClock) -> None:
    run_id = a_run(ledger_path, clock)
    with Ledger.open(ledger_path, clock=clock) as writer, Ledger.read(ledger_path) as reading:
        lease = writer.claim(run_id, "worker-a", ttl_ms=60_000)
        assert reading.run(run_id).phase is RunPhase.PREPARING
        writer.advance(lease, RunPhase.EXPLORING)
        assert reading.run(run_id).phase is RunPhase.EXPLORING
