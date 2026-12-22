"""Backing up a ledger and restoring it (ADR 0028)."""

import hashlib
import os
import sqlite3
import threading
from pathlib import Path

import pytest

from orderwitness.intake.fetch import Stores
from orderwitness.ledger.backup import (
    DATABASE,
    MANIFEST,
    STILL_SPENDING,
    BackupError,
    BackupManifest,
    backup,
    read_manifest,
    restore,
    stop_unfinished,
)
from orderwitness.ledger.budget import Charge
from orderwitness.ledger.cancel import CancelOutcome
from orderwitness.ledger.durable import DurableStore
from orderwitness.ledger.records import AttemptKind, AttemptState, Lease, RunPhase
from orderwitness.ledger.schema import SCHEMA_VERSION
from orderwitness.ledger.store import Ledger
from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Verdict
from tests.unit.ledger.helpers import START_MS, FakeClock, admission, as_version
from tests.unit.ledger.test_deliveries import FIRST, delivery
from tests.unit.ledger.test_fetches import fetch
from tests.unit.ledger.test_resume import TTL, no_receipts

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
    assert (manifest.taken_ms, manifest.schema_version) == (START_MS, SCHEMA_VERSION)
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
    restored = tmp_path / "restored.db"
    restore(tmp_path / "backup", restored)
    with Ledger.open(restored, clock=clock) as copy:
        attempts = copy.attempts(run.run_id)
        assert len(attempts) == manifest.attempts
        assert all(a.state is AttemptState.COMMITTED for a in attempts[:-1])


def test_a_restore_rebuilds_the_ledger_and_its_stores_under_a_new_name(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    done, _ = a_ledger(path, clock)
    backup(path, tmp_path / "backup", clock=clock)
    restored = tmp_path / "elsewhere" / "restored.db"
    restore(tmp_path / "backup", restored)
    with Ledger.open(restored, clock=clock) as copy, Ledger.open(path, clock=clock) as original:
        assert copy.runs() == original.runs()
        for run in original.runs():
            assert copy.events(run.run_id) == original.events(run.run_id)
            assert copy.attempts(run.run_id) == original.attempts(run.run_id)
    assert store(restored, "receipts").get("done-1") == store(path, "receipts").get("done-1")
    assert store(restored, "submissions").get(done) == store(path, "submissions").get(done)


def test_a_restore_never_overwrites(tmp_path: Path, clock: FakeClock) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    backup(path, tmp_path / "backup", clock=clock)
    with pytest.raises(BackupError, match=r"ledger\.db already exists; a restore never overwrites"):
        restore(tmp_path / "backup", path)
    lonely = tmp_path / "new.db"
    Path(f"{lonely}.decisions").mkdir()
    with pytest.raises(BackupError, match=r"new\.db\.decisions already exists"):
        restore(tmp_path / "backup", lonely)
    assert not lonely.exists()


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (lambda b: next((b / "receipts").iterdir()).write_text("{}"), "has changed since the"),
        (lambda b: next((b / "receipts").iterdir()).unlink(), "json is missing"),
        (lambda b: (b / "receipts" / f"{'b' * 64}.json").write_text("{}"), "not in the manifest"),
        (lambda b: (b / MANIFEST).unlink(), "holds no MANIFEST.json"),
        (lambda b: (b / MANIFEST).write_text("{}"), "does not parse"),
    ],
    ids=["changed", "missing", "extra", "no manifest", "bad manifest"],
)
def test_a_restore_refuses_a_backup_that_is_not_whole_and_unchanged(
    tmp_path: Path, clock: FakeClock, damage: object, message: str
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    backup(path, tmp_path / "backup", clock=clock)
    assert callable(damage)
    damage(tmp_path / "backup")
    with pytest.raises(BackupError, match=message):
        restore(tmp_path / "backup", tmp_path / "restored.db")
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith("restored")] == []


def test_a_restore_refuses_a_link_in_the_backup(tmp_path: Path, clock: FakeClock) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    backup(path, tmp_path / "backup", clock=clock)
    outside = tmp_path / "outside.txt"
    outside.write_text("not part of any backup")
    (tmp_path / "backup" / "receipts" / f"{'c' * 64}.json").symlink_to(outside)
    with pytest.raises(BackupError, match="is a link, not a file"):
        restore(tmp_path / "backup", tmp_path / "restored.db")


def test_a_failed_restore_removes_what_it_copied(
    tmp_path: Path, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    backup(path, tmp_path / "backup", clock=clock)
    original = Path.rename

    def fails(self: Path, target: str | os.PathLike[str]) -> Path:
        if Path(target).name == "restored.db":
            raise OSError("the disk filled up")
        return original(self, target)

    monkeypatch.setattr(Path, "rename", fails)
    with pytest.raises(OSError, match="the disk filled up"):
        restore(tmp_path / "backup", tmp_path / "restored.db")
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "backup",
        "ledger.db",
        "ledger.db.receipts",
        "ledger.db.submissions",
    ]


def test_a_restored_ledger_stops_every_run_that_could_still_spend(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    done, open_ = a_ledger(path, clock)
    manifest = backup(path, tmp_path / "backup", clock=clock)
    restored = tmp_path / "restored.db"
    restore(tmp_path / "backup", restored)
    clock.advance(TTL)
    with Ledger.open(restored, clock=clock) as copy:
        (report,) = stop_unfinished(copy, manifest, find_receipt=no_receipts, ttl_ms=TTL)
        assert (report.run_id, report.outcome, report.verdict) == (
            open_,
            CancelOutcome.CLOSED,
            Verdict.CANCELLED,
        )
        assert report.request.reason == (
            "restored from a backup taken at 2027-01-15T08:00:00+00:00;"
            " what this run did after it is unknown"
        )
        assert report.settled is not None
        assert report.settled.lost == ("open-2",)
        assert copy.run(done).phase is RunPhase.VERIFYING
        assert copy.cancellation(done) is None
    with Ledger.open(path, clock=clock) as original:
        assert original.run(open_).phase is RunPhase.PREPARING
        assert original.cancellation(open_) is None


def test_a_run_whose_lease_has_not_ended_waits_and_still_cannot_spend(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    _, open_ = a_ledger(path, clock)
    manifest = backup(path, tmp_path / "backup", clock=clock)
    restored = tmp_path / "restored.db"
    restore(tmp_path / "backup", restored)
    with Ledger.open(restored, clock=clock) as copy:
        (report,) = stop_unfinished(copy, manifest, find_receipt=no_receipts, ttl_ms=TTL)
        assert (report.outcome, report.held_by) == (CancelOutcome.WAITING, "worker-b")
        assert copy.cancellation(open_) == report.request


def test_still_spending_means_queued_preparing_or_exploring() -> None:
    assert {phase.value for phase in STILL_SPENDING} == {"queued", "preparing", "exploring"}


def test_a_version_1_ledger_is_backed_up_as_it_is_and_upgraded_on_restore(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    with sqlite3.connect(path) as db:
        as_version(db, 1)
    manifest = backup(path, tmp_path / "backup", clock=clock)
    assert manifest.schema_version == 1
    restore(tmp_path / "backup", tmp_path / "restored.db")
    with sqlite3.connect(tmp_path / "restored.db") as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_the_manifest_names_no_path_outside_the_backup(tmp_path: Path, clock: FakeClock) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, clock)
    backup(path, tmp_path / "backup", clock=clock)
    text = (tmp_path / "backup" / MANIFEST).read_text()
    assert str(tmp_path) not in text
    assert BackupManifest.model_validate_json(text).format == 1


def a_fetched_ledger(path: Path, clock: FakeClock) -> tuple[Path, Path]:
    """A recorded delivery whose stream, not even UTF-8, and incident are stored beside it."""
    stream, incident = b"\xff a stream need not be text\n", b'{"captured":true}'
    stores = Stores.beside(path)
    sha_stream, sha_incident = (hashlib.sha256(b).hexdigest() for b in (stream, incident))
    stores.streams.mkdir()
    stores.incidents.mkdir()
    stores.stream(sha_stream).write_bytes(stream)
    stores.incident(sha_incident).write_bytes(incident)
    with Ledger.open(path, clock=clock) as ledger:
        ledger.record_delivery(delivery())
        ledger.record_fetch(fetch(stream_sha256=sha_stream, incident_digest=sha_incident))
    return stores.stream(sha_stream), stores.incident(sha_incident)


def test_fetched_streams_and_incidents_are_backed_up_and_restored(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    stream, incident = a_fetched_ledger(path, clock)
    manifest = backup(path, tmp_path / "backup", clock=clock)
    assert sorted(entry.path for entry in manifest.files if entry.path != DATABASE) == [
        f"incidents/{incident.name}",
        f"streams/{stream.name}",
    ]
    restored = tmp_path / "elsewhere" / "restored.db"
    restore(tmp_path / "backup", restored)
    again = Stores.beside(restored)
    assert again.stream(stream.stem).read_bytes() == stream.read_bytes()
    assert again.incident(incident.stem).read_bytes() == incident.read_bytes()
    with Ledger.read(restored, clock=clock) as copy:
        assert len(copy.fetches()) == 1


def test_a_fetched_file_missing_or_changed_fails_the_backup(
    tmp_path: Path, clock: FakeClock
) -> None:
    path = tmp_path / "ledger.db"
    stream, incident = a_fetched_ledger(path, clock)
    incident.write_bytes(b"{}")
    with pytest.raises(BackupError, match=f"{FIRST}'s incident is not the one the ledger"):
        backup(path, tmp_path / "backup", clock=clock)
    stream.unlink()
    with pytest.raises(BackupError, match=f"{FIRST}'s stream, and its file is not stored"):
        backup(path, tmp_path / "backup", clock=clock)
