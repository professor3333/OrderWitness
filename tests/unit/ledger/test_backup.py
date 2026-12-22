"""Backing up a ledger and restoring it (ADR 0028)."""

import sqlite3
import threading
from pathlib import Path

import pytest

from orderwitness.ledger.backup import (
    DATABASE,
    MANIFEST,
    STILL_SPENDING,
    BackupError,
    BackupManifest,
    backup,
    read_manifest,
)
from orderwitness.ledger.budget import Charge
from orderwitness.ledger.durable import DurableStore
from orderwitness.ledger.records import AttemptKind, Lease, RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.models.base import StrictModel
from tests.unit.ledger.helpers import START_MS, FakeClock, admission
from tests.unit.ledger.test_resume import TTL

REPLAYS = 150


class Note(StrictModel):
    text: str


def store(path: Path, name: str) -> DurableStore[Note]:
    return DurableStore(Path(f"{path}.{name}"), Note)


def probe(ledger: Ledger, path: Path, lease: Lease, key: str, *, commit: bool = True) -> None:
    """One replay, its receipt stored before its commit, as a metered runner does it."""
    ledger.reserve(lease, key=key, kind=AttemptKind.PROBE, action_digest=key, worst=Charge.probe())
    ledger.dispatch(lease, key)
    if commit:
        stored = store(path, "receipts").put(key, Note(text=f"receipt of {key}"))
        ledger.commit(lease, key, actual=Charge.probe(), receipt_digest=stored)


def a_ledger(path: Path, clock: FakeClock) -> tuple[str, str]:
    """A run that froze a claim, and one still exploring with a replay in flight."""
    with Ledger.open(path, clock=clock) as ledger:
        done = ledger.admit(admission("job-done"))
        lease = ledger.claim(done.run_id, "worker-a", ttl_ms=TTL)
        ledger.advance(lease, RunPhase.PREPARING)
        ledger.advance(lease, RunPhase.EXPLORING)
        probe(ledger, path, lease, "done-1")
        store(path, "submissions").put(done.run_id, Note(text="the frozen claim"))
        ledger.advance(lease, RunPhase.VERIFYING)
        open_ = ledger.admit(admission("job-open"))
        lease = ledger.claim(open_.run_id, "worker-b", ttl_ms=TTL)
        ledger.advance(lease, RunPhase.PREPARING)
        probe(ledger, path, lease, "open-1")
        probe(ledger, path, lease, "open-2", commit=False)
    return done.run_id, open_.run_id


def test_a_backup_holds_the_database_the_stores_and_a_manifest(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    done, open_ = a_ledger(path, clock)
    manifest = backup(path, tmp_path / "backup", clock=clock)
    assert manifest == read_manifest(tmp_path / "backup")
    assert (manifest.taken_ms, manifest.schema_version) == (START_MS, 2)
    assert (manifest.runs, manifest.attempts) == (2, 3)
    assert manifest.still_spending == (open_,)
    paths = [entry.path for entry in manifest.files]
    assert paths[0] == DATABASE
    assert sorted(p.split("/")[0] for p in paths[1:]) == ["receipts", "receipts", "submissions"]
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "backup",
        "ledger.db",
        "ledger.db.receipts",
        "ledger.db.submissions",
    ]
    assert done not in manifest.still_spending


def test_the_backed_up_database_is_one_file_that_opens_on_its_own(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    backup(path, tmp_path / "backup", clock=clock)
    copy = tmp_path / "backup" / DATABASE
    assert sorted(p.name for p in (tmp_path / "backup").iterdir()) == [
        MANIFEST,
        DATABASE,
        "receipts",
        "submissions",
    ]
    with sqlite3.connect(copy) as db:
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        assert db.execute("SELECT count(*) FROM events").fetchone()[0] > 0


def test_a_backup_never_writes_to_the_ledger_or_its_stores(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    backup(path, tmp_path / "backup", clock=clock)
    after = {
        p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and "backup" not in p.parts
    }
    assert after == before


def test_a_backup_never_overwrites(tmp_path: Path, clock: FakeClock) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    (tmp_path / "taken").mkdir()
    with pytest.raises(BackupError, match="already exists; a backup never overwrites"):
        backup(path, tmp_path / "taken", clock=clock)
    with pytest.raises(BackupError, match="no ledger at"):
        backup(tmp_path / "missing.db", tmp_path / "other", clock=clock)


def test_a_committed_receipt_missing_from_its_store_fails_the_backup_and_leaves_nothing(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    store(path, "receipts").path("open-1").unlink()
    with pytest.raises(BackupError, match="committed probe open-1, and its file is not stored"):
        backup(path, tmp_path / "backup", clock=clock)
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "ledger.db",
        "ledger.db.receipts",
        "ledger.db.submissions",
    ]


def test_a_receipt_changed_after_its_commit_fails_the_backup(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    store(path, "receipts").path("done-1").write_text('{"text":"another receipt"}')
    with pytest.raises(BackupError, match="stored for probe done-1 is not the one the ledger"):
        backup(path, tmp_path / "backup", clock=clock)


def test_a_frozen_claim_missing_from_its_store_fails_the_backup(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    done, _ = a_ledger(path, clock)
    store(path, "submissions").path(done).unlink()
    with pytest.raises(BackupError, match=f"run {done} froze a claim, and the claim is not"):
        backup(path, tmp_path / "backup", clock=clock)


def test_files_being_written_and_strangers_are_left_out(tmp_path: Path, clock: FakeClock) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    receipts = Path(f"{path}.receipts")
    (receipts / f"{'a' * 64}.tmp").write_text("half written")
    (receipts / ".DS_Store").write_text("")
    manifest = backup(path, tmp_path / "backup", clock=clock)
    assert all(entry.path.endswith(".json") or entry.path == DATABASE for entry in manifest.files)


def test_a_backup_taken_while_a_worker_writes_is_consistent(
    tmp_path: Path, clock: FakeClock
) -> None:
    """The snapshot holds what was committed before it, and every receipt it names."""
    path = tmp_path / "ledger.db"
    many = Charge(executions=REPLAYS, tool_calls=REPLAYS)
    with Ledger.open(path, clock=clock) as ledger:
        budget = admission().budget.model_copy(update={"limits": many})
        run = ledger.admit(admission(budget=budget))
        lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
        ledger.advance(lease, RunPhase.PREPARING)
    started, failures = threading.Event(), list[BaseException]()

    def worker() -> None:
        try:
            with Ledger.open(path, clock=clock) as writer:
                for index in range(REPLAYS):
                    probe(writer, path, lease, f"probe-{index}")
                    started.set()
        except BaseException as error:
            failures.append(error)
            started.set()

    thread = threading.Thread(target=worker)
    thread.start()
    started.wait(5)
    try:
        manifest = backup(path, tmp_path / "backup", clock=clock)
    finally:
        thread.join()
    assert failures == []
    assert 1 <= manifest.attempts <= REPLAYS


def test_still_spending_means_queued_preparing_or_exploring() -> None:
    assert {phase.value for phase in STILL_SPENDING} == {"queued", "preparing", "exploring"}


def test_a_version_1_ledger_is_backed_up_as_it_is(tmp_path: Path, clock: FakeClock) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER cancellations_of_open_runs_only")
        db.execute("DROP TRIGGER cancellations_are_never_updated")
        db.execute("DROP TRIGGER cancellations_are_never_deleted")
        db.execute("DROP TABLE cancellations")
        db.execute("PRAGMA user_version = 1")
    manifest = backup(path, tmp_path / "backup", clock=clock)
    assert manifest.schema_version == 1


def test_the_manifest_names_no_path_outside_the_backup(tmp_path: Path, clock: FakeClock) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    backup(path, tmp_path / "backup", clock=clock)
    text = (tmp_path / "backup" / MANIFEST).read_text()
    assert str(tmp_path) not in text
    assert BackupManifest.model_validate_json(text).format == 1
