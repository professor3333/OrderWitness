"""Snapshots of a captured delivery's commit (ADR 0036): every attempt kept, a refusal retried."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.ledger import schema
from orderwitness.ledger.errors import LedgerError
from orderwitness.ledger.records import IntakeCode, Snapshot, SnapshotCode
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import START_MS, FakeClock, as_version
from tests.unit.ledger.test_deliveries import FIRST, SECOND, delivery
from tests.unit.ledger.test_fetches import THIRD, fetch, refused
from tests.unit.ledger.test_store import raw

COMMIT = "c" * 40
TREE = "e" * 64


def snapshot(**changes: Any) -> Snapshot:
    fields: dict[str, Any] = {
        "sequence": 1,
        "repository_id": 11,
        "sha": COMMIT,
        "installation": 7,
        "attempted_ms": 0,
        "code": SnapshotCode.SNAPSHOTTED,
        "reason": "41 files",
        "tree_sha256": TREE,
        "files": 41,
    }
    return Snapshot(**(fields | changes))


def denied(**changes: Any) -> Snapshot:
    fields: dict[str, Any] = {
        "code": SnapshotCode.REFUSED,
        "reason": "GitHub answered 403 to the source archive",
        "status": 403,
        "tree_sha256": None,
        "files": None,
    }
    return snapshot(**(fields | changes))


def captured(ledger: Ledger, delivery_id: str = FIRST, **changes: Any) -> None:
    ledger.record_delivery(delivery(delivery_id, **changes))
    ledger.record_fetch(fetch(delivery_id))


def test_a_commit_is_snapshotted_after_a_refusal_and_then_settled(
    ledger: Ledger, clock: FakeClock
) -> None:
    captured(ledger)
    assert [d.delivery_id for d in ledger.unsnapshotted()] == [FIRST]
    clock.advance(1_000)
    first = ledger.record_snapshot(denied())
    assert first == denied(attempted_ms=START_MS + 1_000)
    assert [d.delivery_id for d in ledger.unsnapshotted()] == [FIRST]
    clock.advance(1_000)
    second = ledger.record_snapshot(snapshot())
    assert second == snapshot(sequence=2, attempted_ms=START_MS + 2_000)
    assert ledger.unsnapshotted() == ()
    assert ledger.snapshot(11, COMMIT) == second
    assert ledger.snapshots() == (first, second)
    with pytest.raises(LedgerError, match="is settled: snapshotted"):
        ledger.record_snapshot(denied())


@pytest.mark.parametrize(
    "code", [SnapshotCode.WRONG_COMMIT, SnapshotCode.TOO_LARGE, SnapshotCode.BAD_ARCHIVE]
)
def test_an_archive_that_was_judged_is_not_tried_again(ledger: Ledger, code: SnapshotCode) -> None:
    captured(ledger)
    ledger.record_snapshot(snapshot(code=code, reason="judged", tree_sha256=None, files=None))
    assert ledger.unsnapshotted() == ()
    with pytest.raises(LedgerError, match=f"is settled: {code}"):
        ledger.record_snapshot(snapshot())


def test_deliveries_of_one_commit_share_its_snapshot(ledger: Ledger, clock: FakeClock) -> None:
    captured(ledger)
    clock.advance(1)
    captured(ledger, SECOND, workflow_run_id=6)
    clock.advance(1)
    captured(ledger, THIRD, workflow_run_id=7, sha="d" * 40)
    assert [d.delivery_id for d in ledger.unsnapshotted()] == [FIRST, THIRD]
    ledger.record_snapshot(snapshot())
    assert [d.delivery_id for d in ledger.unsnapshotted()] == [THIRD]


def test_only_a_captured_deliverys_commit_is_snapshotted(ledger: Ledger) -> None:
    ledger.record_delivery(delivery())
    ledger.record_delivery(delivery(SECOND, code=IntakeCode.NOT_A_FAILURE, reason="passed"))
    assert ledger.unsnapshotted() == ()
    with pytest.raises(LedgerError, match="not named by a captured delivery"):
        ledger.record_snapshot(snapshot())
    ledger.record_fetch(refused())
    assert ledger.unsnapshotted() == ()
    with pytest.raises(LedgerError, match="not named by a captured delivery"):
        ledger.record_snapshot(snapshot())


def test_another_installation_cannot_snapshot_the_commit(ledger: Ledger) -> None:
    captured(ledger)
    with pytest.raises(LedgerError, match="installation 8"):
        ledger.record_snapshot(snapshot(installation=8))


def test_a_snapshot_has_a_tree_exactly_when_it_was_made() -> None:
    with pytest.raises(ValidationError, match="tree digest and file count"):
        snapshot(tree_sha256=None)
    with pytest.raises(ValidationError, match="tree digest and file count"):
        denied(files=3)
    with pytest.raises(ValidationError, match="status code exactly"):
        denied(status=None)
    with pytest.raises(ValidationError, match="status code exactly"):
        snapshot(status=404)


def test_the_database_keeps_every_attempt_and_settles_a_commit(
    ledger: Ledger, ledger_path: Path
) -> None:
    captured(ledger)
    ledger.record_snapshot(snapshot())
    db = raw(ledger_path)
    with pytest.raises(sqlite3.IntegrityError, match="never changed"):
        db.execute("UPDATE snapshots SET reason = 'other'")
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        db.execute("DELETE FROM snapshots")
    with pytest.raises(sqlite3.IntegrityError, match="is settled once"):
        db.execute(
            "INSERT INTO snapshots (sequence, repository_id, sha, installation, attempted_ms,"
            " code, reason, status) VALUES (2, 11, ?, 7, 0, 'refused', 'x', 403)",
            (COMMIT,),
        )
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        db.execute(
            "INSERT INTO snapshots (sequence, repository_id, sha, installation, attempted_ms,"
            " code, reason) VALUES (2, 11, ?, 7, 0, 'snapshotted', 'x')",
            ("d" * 40,),
        )


def test_a_version_5_ledger_opens_with_the_table_added_and_reads_without(
    ledger_path: Path, clock: FakeClock
) -> None:
    with Ledger.open(ledger_path, clock=clock) as ledger:
        captured(ledger)
    db = raw(ledger_path)
    as_version(db, 5)
    db.close()
    with Ledger.read(ledger_path, clock=clock) as reading:
        assert reading.snapshots() == ()
        assert reading.snapshot(11, COMMIT) is None
        assert [d.delivery_id for d in reading.unsnapshotted()] == [FIRST]
    with Ledger.open(ledger_path, clock=clock) as ledger:
        ledger.record_snapshot(snapshot())
    assert raw(ledger_path).execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION


def test_a_trigger_message_cannot_hold_a_quote() -> None:
    with pytest.raises(ValueError, match="cannot hold a quote"):
        schema._abort("t", "BEFORE DELETE ON snapshots", "a commit's snapshot")
