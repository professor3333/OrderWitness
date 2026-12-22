"""A job's ledger, backed up and restored (ADR 0028): what finished replays for free, and what
was still running can never pay again from the copy."""

from pathlib import Path

import pytest

from orderwitness.controller.job import JobEnd, LoopStop
from orderwitness.ledger.backup import backup, restore, stop_unfinished
from orderwitness.ledger.cancel import CancelOutcome
from orderwitness.ledger.records import AttemptState, RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from tests.unit.controller.test_job import run
from tests.unit.controller.world import World
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_metered import WorkerStoppedError
from tests.unit.ledger.test_resume import TTL, no_receipts


def restored(tmp_path: Path, clock: FakeClock) -> tuple[Path, Ledger]:
    """Back up the job's ledger, restore it elsewhere, and stop what could still spend."""
    manifest = backup(tmp_path / "ledger.db", tmp_path / "backup", clock=clock)
    restore(tmp_path / "backup", tmp_path / "restored" / "ledger.db")
    copy = Ledger.open(tmp_path / "restored" / "ledger.db", clock=clock)
    stop_unfinished(copy, manifest, find_receipt=no_receipts, ttl_ms=TTL)
    return tmp_path / "restored", copy


def test_a_finished_job_replays_from_a_restored_ledger_and_pays_for_nothing(
    ledger: Ledger, tmp_path: Path
) -> None:
    first = run(ledger, tmp_path, World())
    assert first.end is JobEnd.SUBMITTED
    where, copy = restored(tmp_path, FakeClock())
    with copy:
        assert copy.run(first.run_id).phase is RunPhase.VERIFYING
        assert copy.cancellation(first.run_id) is None
        idle = World()
        again = run(copy, where, idle)
    assert again.resumed
    assert (again.steps, again.submission, again.spent) == (
        first.steps,
        first.submission,
        first.spent,
    )
    assert (again.probes_paid, again.probes_reused, idle.calls) == (0, first.probes_paid, [])


def test_a_job_cut_short_before_the_backup_never_pays_again_from_the_copy(
    ledger: Ledger, tmp_path: Path
) -> None:
    with pytest.raises(WorkerStoppedError):
        run(ledger, tmp_path, World(stop_at=2))
    (only,) = ledger.runs()
    where, copy = restored(tmp_path, FakeClock())
    with copy:
        idle = World()
        report = run(copy, where, idle)
        assert (report.end, report.stop, report.verdict) == (
            JobEnd.CLOSED,
            LoopStop.CANCELLED,
            Verdict.CANCELLED,
        )
        assert (report.probes_paid, idle.calls) == (0, [])
        states = [attempt.state for attempt in copy.attempts(only.run_id)]
        assert states == [AttemptState.COMMITTED] * 2 + [AttemptState.LOST]
        request = copy.cancellation(only.run_id)
        assert request is not None
        assert request.reason.startswith("restored from a backup taken at ")
    # The original is untouched: its own worker resumes it and finishes the job.
    finished = run(ledger, tmp_path, World())
    assert (finished.end, finished.resumed) == (JobEnd.SUBMITTED, True)


def test_a_restore_waits_for_a_live_lease_but_records_its_request_at_once(
    ledger: Ledger, tmp_path: Path
) -> None:
    with pytest.raises(WorkerStoppedError):
        run(ledger, tmp_path, World(stop_at=2))
    manifest = backup(tmp_path / "ledger.db", tmp_path / "backup", clock=FakeClock())
    restore(tmp_path / "backup", tmp_path / "restored.db")
    with Ledger.open(tmp_path / "restored.db", clock=FakeClock()) as copy:
        (report,) = stop_unfinished(copy, manifest, find_receipt=no_receipts, ttl_ms=TTL)
        assert (report.outcome, report.held_by) == (CancelOutcome.WAITING, "ow-investigate")
        assert copy.cancellation(report.run_id) == report.request
