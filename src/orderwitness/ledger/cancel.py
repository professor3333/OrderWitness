"""Cancelling a run from outside its worker (ADR 0027).

The request is recorded first, whatever happens next. A worker holding a live lease honours
it at its next reservation and closes the run itself. With no live lease, because the
worker died, never started or finished searching, the canceller takes the lease, settles
what was left open the way resuming does, and closes the run.
"""

from __future__ import annotations

from enum import StrEnum

from orderwitness.ledger.errors import LeaseHeldError
from orderwitness.ledger.records import Cancellation, RunPhase, RunState
from orderwitness.ledger.resume import Binding, ReceiptLookup, ResumeReport, resume
from orderwitness.ledger.store import Ledger
from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Verdict

CANCELLER = "ow-cancel"
"""The worker name a canceller takes the lease under, so the run's events say who closed it."""


class CancelOutcome(StrEnum):
    CLOSED = "closed"
    """This call closed the run as cancelled."""
    WAITING = "waiting"
    """Another worker holds a live lease; it stops before its next paid step."""
    ALREADY_CLOSED = "already_closed"
    """The run was closed before, honouring this same request."""


class CancelReport(StrictModel):
    run_id: str
    request: Cancellation
    outcome: CancelOutcome
    verdict: Verdict | None
    held_by: str | None = None
    """The worker that stops at its next step, when the outcome is ``waiting``."""
    held_until_ms: int | None = None
    settled: ResumeReport | None = None
    """What the canceller settled before closing the run, when it closed it."""


def cancel(
    ledger: Ledger, run_id: str, *, reason: str, find_receipt: ReceiptLookup, ttl_ms: int
) -> CancelReport:
    """Record the request, and close the run now if no other worker holds it."""
    request = ledger.request_cancel(run_id, reason=reason)
    run = ledger.run(run_id)
    if run.phase is RunPhase.CLOSED:
        return CancelReport(
            run_id=run_id,
            request=request,
            outcome=CancelOutcome.ALREADY_CLOSED,
            verdict=run.verdict,
        )
    if _held(ledger, run):
        return _waiting(run, request)
    binding = Binding(source_sha=run.source_sha, image=run.image, policy_hash=run.policy_hash)
    try:
        settled = resume(
            ledger,
            run_id,
            worker=CANCELLER,
            binding=binding,
            find_receipt=find_receipt,
            ttl_ms=ttl_ms,
        )
    except LeaseHeldError:
        return _waiting(ledger.run(run_id), request)
    state = ledger.conclude(settled.lease, Verdict.CANCELLED, reason=request.closing_reason())
    return CancelReport(
        run_id=run_id,
        request=request,
        outcome=CancelOutcome.CLOSED,
        verdict=state.verdict,
        settled=settled,
    )


def _held(ledger: Ledger, run: RunState) -> bool:
    """Whether another worker's lease on the run is still live."""
    until = run.lease_until_ms
    return run.lease_owner not in (None, CANCELLER) and until is not None and until > ledger.now()


def _waiting(run: RunState, request: Cancellation) -> CancelReport:
    return CancelReport(
        run_id=run.run_id,
        request=request,
        outcome=CancelOutcome.WAITING,
        verdict=None,
        held_by=run.lease_owner,
        held_until_ms=run.lease_until_ms,
    )
