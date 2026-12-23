"""Guest output past its retention, aged by when the ledger says each replay settled (ADR 0044)."""

import os
from pathlib import Path
from typing import Any

import pytest

from orderwitness.ledger.backup import backup, restore
from orderwitness.ledger.budget import DEFAULT_BUDGET
from orderwitness.ledger.durable import DurableStore
from orderwitness.ledger.metered import ReceiptStore
from orderwitness.ledger.purge import DAY_MS, Retention, purge, retention
from orderwitness.ledger.records import AttemptState, RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.sandbox import RunReceipt
from tests.unit.ledger.helpers import FakeClock, admission
from tests.unit.ledger.test_guest_output import PrintingRunner, outputs
from tests.unit.ledger.test_metered import TTL, ScriptedRunner, metered, search, started


def receipts(ledger_path: Path) -> ReceiptStore:
    return ReceiptStore(Path(f"{ledger_path}.receipts"))


def searched(ledger: Ledger, store: ReceiptStore, job_key: str = "job-1") -> str:
    """Search one new run, its guest printing; return the run's id."""
    lease = ledger.claim(
        ledger.admit(admission(job_key, budget=DEFAULT_BUDGET)).run_id, "worker-a", ttl_ms=TTL
    )
    ledger.advance(lease, RunPhase.PREPARING)
    ledger.advance(lease, RunPhase.EXPLORING)
    search(metered(PrintingRunner(), ledger, store, lease, lease.run_id))
    return lease.run_id


def output_of(store: ReceiptStore, ledger: Ledger, run_id: str) -> list[Path]:
    return [store.output_path(a.key) for a in ledger.attempts(run_id)]


def touch(path: Path, ms: int) -> None:
    os.utime(path, ns=(ms * 1_000_000, ms * 1_000_000))


def test_outputs_of_replays_settled_long_enough_ago_are_due_and_the_rest_are_kept(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    store = receipts(ledger_path)
    old = searched(ledger, store)
    clock.advance(8 * DAY_MS)
    new = searched(ledger, store, "job-2")
    found = retention(ledger, store, now_ms=clock.now, days=7)
    assert [o.path for o in found.expired] == sorted(output_of(store, ledger, old))
    assert all(o.named for o in found.expired)
    assert found.younger == len(ledger.attempts(new))
    assert (found.unsettled, found.inside) == (0, 0)
    at_the_boundary = retention(ledger, store, now_ms=clock.now, days=8)
    assert [o.path for o in at_the_boundary.expired] == sorted(output_of(store, ledger, old))
    assert retention(ledger, store, now_ms=clock.now, days=9).younger == len(outputs(store))
    assert len(retention(ledger, store, now_ms=clock.now, days=0).expired) == len(outputs(store))


def test_age_comes_from_the_ledger_not_from_the_file(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    store = receipts(ledger_path)
    old = searched(ledger, store)
    clock.advance(8 * DAY_MS)
    new = searched(ledger, store, "job-2")
    for path in output_of(store, ledger, old):
        touch(path, clock.now)
    for path in output_of(store, ledger, new):
        touch(path, clock.now - 30 * DAY_MS)
    found = retention(ledger, store, now_ms=clock.now, days=7)
    assert [o.path for o in found.expired] == sorted(output_of(store, ledger, old))
    assert found.younger == len(ledger.attempts(new))


def test_the_output_of_a_replay_still_going_is_left_alone(
    ledger: Ledger, ledger_path: Path, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = receipts(ledger_path)
    lease = started(ledger)

    def stopped(self: Ledger, *args: Any, **kwargs: Any) -> Any:
        raise KeyboardInterrupt

    monkeypatch.setattr(Ledger, "commit", stopped)
    with pytest.raises(KeyboardInterrupt):
        search(metered(PrintingRunner(), ledger, store, lease, lease.run_id))
    (going,) = ledger.attempts(lease.run_id)
    assert going.state is AttemptState.DISPATCHED
    assert store.output_path(going.key).is_file()
    clock.advance(30 * DAY_MS)
    found = retention(ledger, store, now_ms=clock.now, days=7)
    assert (found.expired, found.younger, found.unsettled) == ((), 0, 1)


def test_an_output_no_attempt_names_is_aged_by_its_file(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    store = receipts(ledger_path)
    stray = store.output_path("not an attempt of this ledger")
    stray.write_text("printed")
    touch(stray, clock.now - 10 * DAY_MS)
    found = retention(ledger, store, now_ms=clock.now, days=7)
    assert [(o.path, o.named, o.size) for o in found.expired] == [(stray, False, 7)]
    touch(stray, clock.now - DAY_MS)
    found = retention(ledger, store, now_ms=clock.now, days=7)
    assert (found.expired, found.younger) == ((), 1)


def test_only_output_files_are_considered(ledger: Ledger, ledger_path: Path) -> None:
    store = receipts(ledger_path)
    (store.directory / f"{'a' * 64}.out.tmp").write_text("half written")
    (store.directory / "notes.out").write_text("not ours")
    (store.directory / f"{'b' * 64}.out").mkdir()
    (store.directory / f"{'c' * 64}.out").symlink_to(store.directory / "notes.out")
    found = retention(ledger, store, now_ms=10**15, days=0)
    assert (found.expired, found.younger) == ((), 0)


class StoreBeforeOutputsWereKeptApart(ReceiptStore):
    def put(self, key: str, receipt: RunReceipt) -> str:
        return DurableStore.put(self, key, receipt)


def test_older_receipts_that_hold_their_output_inside_are_counted_and_kept(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    older = StoreBeforeOutputsWereKeptApart(Path(f"{ledger_path}.receipts"))
    lease = started(ledger)
    search(metered(PrintingRunner(), ledger, older, lease, lease.run_id))
    store = receipts(ledger_path)
    assert retention(ledger, store, now_ms=clock.now, days=7).inside == 0
    clock.advance(7 * DAY_MS)
    found = retention(ledger, store, now_ms=clock.now, days=7)
    assert (found.expired, found.inside) == ((), len(ledger.attempts(lease.run_id)))


def test_purged_outputs_are_gone_and_the_job_replays_the_same(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    store = receipts(ledger_path)
    lease = started(ledger)
    first = search(metered(PrintingRunner(), ledger, store, lease, lease.run_id))
    clock.advance(7 * DAY_MS)
    found = retention(ledger, store, now_ms=clock.now, days=7)
    assert purge(found.expired) == ()
    assert outputs(store) == []
    assert all(store.output(a.key) is None for a in ledger.attempts(lease.run_id))
    inner = ScriptedRunner()
    assert search(metered(inner, ledger, store, None, lease.run_id)) == first
    assert inner.calls == []
    assert retention(ledger, store, now_ms=clock.now, days=7).expired == ()


@pytest.mark.skipif(os.geteuid() == 0, reason="root removes files from a read-only directory")
def test_an_output_that_cannot_be_removed_is_reported(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    store = receipts(ledger_path)
    searched(ledger, store)
    found = retention(ledger, store, now_ms=clock.now, days=0)
    store.directory.chmod(0o555)
    try:
        failed = purge(found.expired)
    finally:
        store.directory.chmod(0o755)
    assert failed == found.expired


def test_a_retention_cannot_be_negative(ledger: Ledger, ledger_path: Path) -> None:
    with pytest.raises(ValueError, match="negative"):
        retention(ledger, receipts(ledger_path), now_ms=0, days=-1)


def test_a_ledger_without_a_receipt_store_has_nothing_to_purge(
    ledger: Ledger, tmp_path: Path
) -> None:
    store = ReceiptStore(tmp_path / "receipts")
    store.directory.rmdir()
    assert retention(ledger, store, now_ms=0, days=0) == Retention((), 0, 0, 0)


def test_a_backup_leaves_the_outputs_out_and_its_restored_ledger_still_replays(
    ledger: Ledger, ledger_path: Path, clock: FakeClock, tmp_path: Path
) -> None:
    store = receipts(ledger_path)
    lease = started(ledger)
    first = search(metered(PrintingRunner(), ledger, store, lease, lease.run_id))
    copy = tmp_path / "backup"
    backup(ledger_path, copy, clock=clock)
    assert list((copy / "receipts").glob("*.out")) == []
    assert len(list((copy / "receipts").glob("*.json"))) == len(ledger.attempts(lease.run_id))
    restored = tmp_path / "restored.db"
    restore(copy, restored)
    with Ledger.open(restored, clock=clock) as again:
        kept = receipts(restored)
        inner = ScriptedRunner()
        assert search(metered(inner, again, kept, None, lease.run_id)) == first
        assert inner.calls == []
        assert all(kept.output(a.key) is None for a in again.attempts(lease.run_id))
