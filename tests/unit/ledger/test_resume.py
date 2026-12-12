"""A resumed worker settles what was in flight, and a restart buys nothing."""

import pytest

from orderwitness.ledger.budget import ZERO, Charge
from orderwitness.ledger.errors import BindingMismatchError, RunClosedError, StaleLeaseError
from orderwitness.ledger.records import Attempt, AttemptKind, AttemptState, Lease, RunPhase
from orderwitness.ledger.resume import Binding, FoundReceipt, resume
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from tests.unit.ledger.helpers import SMALL, FakeClock, admission

TTL = 30_000
BINDING = Binding(source_sha="886d7de", image="sha256:aaaa", policy_hash="policy-1")
PAID = Charge.decision(input_tokens=500, max_output_tokens=150, api_microusd=3_750)


def no_receipts(attempt: Attempt) -> FoundReceipt | None:
    return None


def crashed_worker(ledger: Ledger) -> tuple[str, Lease]:
    """A worker that reserved three actions, dispatched two, and died before any receipt."""
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.advance(lease, RunPhase.PREPARING)
    for key in ("probe-ran", "probe-queued"):
        ledger.reserve(
            lease, key=key, kind=AttemptKind.PROBE, action_digest=key, worst=Charge.probe()
        )
    ledger.reserve(lease, key="paid-call", kind=AttemptKind.DECISION, action_digest="d", worst=PAID)
    ledger.dispatch(lease, "probe-ran")
    ledger.dispatch(lease, "paid-call")
    return run.run_id, lease


def test_resume_releases_the_undispatched_and_charges_the_unacknowledged(
    ledger: Ledger, clock: FakeClock
) -> None:
    run_id, _ = crashed_worker(ledger)
    clock.advance(TTL)
    report = resume(
        ledger, run_id, worker="worker-b", binding=BINDING, find_receipt=no_receipts, ttl_ms=TTL
    )
    assert report.released == ("probe-queued",)
    assert report.lost == ("probe-ran", "paid-call")
    assert report.committed == ()
    state = ledger.run(run_id)
    assert state.reserved == ZERO
    assert state.spent == Charge.probe() + PAID
    assert report.remaining == SMALL.limits - Charge.probe() - PAID
    assert ledger.attempt("paid-call").actual == PAID


def test_a_receipt_left_behind_is_committed_at_its_actual_cost(
    ledger: Ledger, clock: FakeClock
) -> None:
    run_id, _ = crashed_worker(ledger)
    clock.advance(TTL)

    def stored(attempt: Attempt) -> FoundReceipt | None:
        if attempt.key == "probe-ran":
            return FoundReceipt(digest="receipt-1", actual=Charge.probe())
        return None

    report = resume(
        ledger, run_id, worker="worker-b", binding=BINDING, find_receipt=stored, ttl_ms=TTL
    )
    assert (report.committed, report.lost) == (("probe-ran",), ("paid-call",))
    assert ledger.attempt("probe-ran").receipt_digest == "receipt-1"


def test_a_receipt_the_ledger_refuses_is_charged_in_full(ledger: Ledger, clock: FakeClock) -> None:
    run_id, _ = crashed_worker(ledger)
    clock.advance(TTL)

    def inflated(attempt: Attempt) -> FoundReceipt | None:
        return FoundReceipt(digest=f"r-{attempt.key}", actual=Charge(executions=2, tool_calls=2))

    report = resume(
        ledger, run_id, worker="worker-b", binding=BINDING, find_receipt=inflated, ttl_ms=TTL
    )
    assert report.refused_receipts == ("probe-ran", "paid-call")
    assert report.lost == ("probe-ran", "paid-call")
    assert ledger.attempt("probe-ran").state is AttemptState.LOST


def test_the_dead_worker_is_fenced_out(ledger: Ledger, clock: FakeClock) -> None:
    run_id, old = crashed_worker(ledger)
    clock.advance(TTL)
    report = resume(
        ledger, run_id, worker="worker-b", binding=BINDING, find_receipt=no_receipts, ttl_ms=TTL
    )
    assert report.lease.fence == old.fence + 1
    with pytest.raises(StaleLeaseError):
        ledger.reserve(
            old, key="late", kind=AttemptKind.PROBE, action_digest="late", worst=Charge.probe()
        )


def test_a_restart_resets_neither_spending_nor_the_deadline(
    ledger: Ledger, clock: FakeClock
) -> None:
    run_id, _ = crashed_worker(ledger)
    admitted = ledger.run(run_id)
    clock.advance(TTL)
    resume(ledger, run_id, worker="worker-a", binding=BINDING, find_receipt=no_receipts, ttl_ms=TTL)
    after = ledger.run(run_id)
    assert (after.deadline_ms, after.search_deadline_ms, after.limits) == (
        admitted.deadline_ms,
        admitted.search_deadline_ms,
        admitted.limits,
    )
    assert after.spent.covers(Charge.probe() + PAID)


def test_a_retry_is_a_new_attempt_paid_from_what_remains(ledger: Ledger, clock: FakeClock) -> None:
    run_id, _ = crashed_worker(ledger)
    clock.advance(TTL)
    report = resume(
        ledger, run_id, worker="worker-b", binding=BINDING, find_receipt=no_receipts, ttl_ms=TTL
    )
    settled = ledger.reserve(
        report.lease,
        key="probe-ran",
        kind=AttemptKind.PROBE,
        action_digest="probe-ran",
        worst=Charge.probe(),
    )
    assert settled.state is AttemptState.LOST
    retry = ledger.reserve(
        report.lease,
        key="probe-ran#2",
        kind=AttemptKind.PROBE,
        action_digest="probe-ran",
        worst=Charge.probe(),
    )
    assert retry.state is AttemptState.RESERVED
    assert ledger.run(run_id).remaining.executions == SMALL.limits.executions - 2


@pytest.mark.parametrize("field", ["source_sha", "image", "policy_hash"])
def test_another_source_image_or_policy_is_refused_before_anything_changes(
    ledger: Ledger, clock: FakeClock, field: str
) -> None:
    run_id, _ = crashed_worker(ledger)
    clock.advance(TTL)
    before = ledger.run(run_id)
    changed = BINDING.model_copy(update={field: "something-else"})
    with pytest.raises(BindingMismatchError, match=field):
        resume(
            ledger, run_id, worker="worker-b", binding=changed, find_receipt=no_receipts, ttl_ms=TTL
        )
    assert ledger.run(run_id) == before


def test_a_closed_run_cannot_be_resumed(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.conclude(lease, Verdict.CANCELLED, reason="owner asked")
    with pytest.raises(RunClosedError):
        resume(
            ledger,
            run.run_id,
            worker="worker-a",
            binding=BINDING,
            find_receipt=no_receipts,
            ttl_ms=TTL,
        )


def test_resuming_past_the_deadline_settles_and_says_so(ledger: Ledger, clock: FakeClock) -> None:
    run_id, _ = crashed_worker(ledger)
    clock.now = ledger.run(run_id).deadline_ms
    report = resume(
        ledger, run_id, worker="worker-b", binding=BINDING, find_receipt=no_receipts, ttl_ms=TTL
    )
    assert report.deadline_passed
    ledger.advance(report.lease, RunPhase.INCONCLUSIVE)
    closed = ledger.conclude(report.lease, Verdict.INCONCLUSIVE, reason="deadline passed")
    assert closed.verdict is Verdict.INCONCLUSIVE
