"""Cancelling from outside the worker (ADR 0027): a request, and a close if no one holds the run."""

import time
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.ledger.budget import ZERO, Charge
from orderwitness.ledger.cancel import CANCELLER, CancelOutcome, cancel
from orderwitness.ledger.records import Attempt, AttemptState, EventKind, RunPhase
from orderwitness.ledger.resume import FoundReceipt
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from tests.unit.ledger.helpers import FakeClock, admission
from tests.unit.ledger.test_resume import TTL, crashed_worker, no_receipts

REASON = "the owner withdrew the incident"


def test_with_no_worker_holding_it_the_canceller_settles_and_closes_the_run(
    ledger: Ledger, clock: FakeClock
) -> None:
    run_id, _ = crashed_worker(ledger)
    clock.advance(TTL)
    report = cancel(ledger, run_id, reason=REASON, find_receipt=no_receipts, ttl_ms=TTL)
    assert (report.outcome, report.verdict) == (CancelOutcome.CLOSED, Verdict.CANCELLED)
    assert report.settled is not None
    assert (report.settled.released, report.settled.lost) == (
        ("probe-queued",),
        ("probe-ran", "paid-call"),
    )
    state = ledger.run(run_id)
    assert (state.phase, state.verdict, state.reserved) == (
        RunPhase.CLOSED,
        Verdict.CANCELLED,
        ZERO,
    )
    events = ledger.events(run_id)
    claims = [e.data()["worker"] for e in events if e.kind is EventKind.LEASE_CLAIMED]
    assert claims[-1] == CANCELLER
    assert events[-1].data()["reason"] == report.request.closing_reason()


def test_a_receipt_the_worker_left_behind_is_committed_not_charged_in_full(
    ledger: Ledger, clock: FakeClock
) -> None:
    run_id, _ = crashed_worker(ledger)
    clock.advance(TTL)

    def stored(attempt: Attempt) -> FoundReceipt | None:
        if attempt.key != "probe-ran":
            return None
        return FoundReceipt(digest="receipt-ran", actual=Charge.probe())

    report = cancel(ledger, run_id, reason=REASON, find_receipt=stored, ttl_ms=TTL)
    assert report.settled is not None
    assert report.settled.committed == ("probe-ran",)
    assert ledger.attempt("probe-ran").state is AttemptState.COMMITTED


def test_a_live_worker_keeps_the_run_and_closes_it_itself(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    report = cancel(ledger, run.run_id, reason=REASON, find_receipt=no_receipts, ttl_ms=TTL)
    assert (report.outcome, report.held_by, report.held_until_ms) == (
        CancelOutcome.WAITING,
        "worker-a",
        lease.until_ms,
    )
    assert ledger.run(run.run_id).phase is RunPhase.QUEUED
    assert ledger.cancellation(run.run_id) == report.request


def test_a_run_never_started_closes_at_once(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    report = cancel(ledger, run.run_id, reason=REASON, find_receipt=no_receipts, ttl_ms=TTL)
    assert report.outcome is CancelOutcome.CLOSED
    assert report.settled is not None
    assert report.settled.released == report.settled.lost == report.settled.committed == ()


def test_a_canceller_that_died_while_closing_is_taken_over_by_the_next(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    ledger.claim(run.run_id, CANCELLER, ttl_ms=TTL)
    report = cancel(ledger, run.run_id, reason=REASON, find_receipt=no_receipts, ttl_ms=TTL)
    assert report.outcome is CancelOutcome.CLOSED


def test_cancelling_again_reports_the_close_and_the_first_request(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    first = cancel(ledger, run.run_id, reason=REASON, find_receipt=no_receipts, ttl_ms=TTL)
    again = cancel(ledger, run.run_id, reason="again", find_receipt=no_receipts, ttl_ms=TTL)
    assert (again.outcome, again.verdict, again.request) == (
        CancelOutcome.ALREADY_CLOSED,
        Verdict.CANCELLED,
        first.request,
    )


# The command, on a ledger with a wall clock, as a person runs it.


def on_disk(path: Path, *, worker_ttl_ms: int | None, ago_ms: int = 0) -> str:
    """A run in a ledger file, held by a worker for ``worker_ttl_ms``, or by none.

    The worker claims and starts the run ``ago_ms`` before now, by the wall clock.
    """
    then = FakeClock(time.time_ns() // 1_000_000 - ago_ms)
    with Ledger.open(path, clock=then) as ledger:
        run = ledger.admit(admission())
        if worker_ttl_ms is not None:
            lease = ledger.claim(run.run_id, "worker-a", ttl_ms=worker_ttl_ms)
            ledger.advance(lease, RunPhase.PREPARING)
    return run.run_id


def test_ow_cancel_closes_a_run_whose_worker_is_gone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    run_id = on_disk(path, worker_ttl_ms=1_000, ago_ms=60_000)
    assert main(["cancel", "--ledger", str(path), run_id, "--reason", REASON]) == 0
    out = capsys.readouterr().out
    assert out.startswith(f"run {run_id} closed as cancelled; cancellation requested ")
    assert out.splitlines()[0].endswith(f": {REASON}")
    with Ledger.open(path) as ledger:
        assert ledger.run(run_id).verdict is Verdict.CANCELLED
    assert sorted(p.name for p in tmp_path.iterdir() if p.is_dir()) == []


def test_ow_cancel_leaves_a_held_run_to_its_worker(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    run_id = on_disk(path, worker_ttl_ms=600_000)
    assert main(["cancel", "--ledger", str(path), run_id]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].endswith(": requested with ow cancel")
    assert lines[1].startswith("  worker-a holds the run until ")
    assert lines[-1] == f"  ow cancel --ledger {path} {run_id}"
    with Ledger.open(path) as ledger:
        assert ledger.run(run_id).phase is RunPhase.PREPARING
        assert ledger.cancellation(run_id) is not None


def test_ow_cancel_refuses_what_it_cannot_cancel(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    assert main(["cancel", "--ledger", str(path), "r0"]) == 2
    assert not path.exists()
    run_id = on_disk(path, worker_ttl_ms=None)
    assert main(["cancel", "--ledger", str(path), "r0"]) == 2
    assert main(["cancel", "--ledger", str(path), run_id, "--reason", " "]) == 2
    with Ledger.open(path) as ledger:
        lease = ledger.claim(run_id, "worker-a", ttl_ms=TTL)
        ledger.conclude(lease, Verdict.STALE, reason="the source moved on")
    assert main(["cancel", "--ledger", str(path), run_id]) == 2
    errors = capsys.readouterr().err.splitlines()
    assert errors == [
        f"ow cancel: no ledger at {path}",
        "ow cancel: the ledger refused: no run 'r0' in this ledger [INVALID_REF]",
        "ow cancel: --reason must be 1 to 500 characters",
        f"ow cancel: the ledger refused: run {run_id} is closed as stale [CLOSED]",
    ]
