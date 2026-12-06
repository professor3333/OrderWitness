"""Judge one replay of a victim against the incident's target failure signature."""

from __future__ import annotations

from enum import StrEnum

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Outcome, ProbeResult
from orderwitness.models.signature import FailureSignature
from orderwitness.sandbox.receipt import RunReceipt

_NOT_DECISIVE = frozenset({Outcome.SKIPPED, Outcome.XFAILED, Outcome.XPASSED})


class InvalidReason(StrEnum):
    """Why a replay cannot count as evidence."""

    TIMED_OUT = "timed_out"
    STREAM_ERROR = "stream_error"
    INCOMPLETE = "incomplete"
    COLLECTION_ERROR = "collection_error"
    DRIFT = "drift"
    ORDER_MISMATCH = "order_mismatch"
    PREDECESSOR_NOT_CLEAN = "predecessor_not_clean"
    VICTIM_NOT_RUN = "victim_not_run"
    VICTIM_NOT_DECISIVE = "victim_not_decisive"
    INTERVENTION_MISSING = "intervention_missing"
    SHAM_NOT_INERT = "sham_not_inert"
    DONOR_INVALID = "donor_invalid"


class Observation(StrictModel):
    """The classified outcome of one replay."""

    result: ProbeResult
    reason: InvalidReason | None = None
    victim_signature: FailureSignature | None = None


def classify(
    receipt: RunReceipt,
    victim: str,
    target: FailureSignature,
    *,
    require_clean_predecessors: bool = True,
) -> Observation:
    """Classify the victim's outcome in ``receipt``. The victim must be the last requested node.

    By default every predecessor must pass all of its phases: a pair run where
    the polluter itself failed or skipped is not evidence about the victim.
    Polluter search relaxes only that rule, because a candidate subset may
    hold other order-dependent tests whose failures say nothing about this
    victim. Every other rule still applies.
    """
    if not receipt.requested or receipt.requested[-1] != victim:
        raise ValueError("the victim must be the last node of the requested order")

    reason = _invalid_reason(receipt, victim, require_clean_predecessors)
    if reason is not None:
        return Observation(result=ProbeResult.INVALID, reason=reason)

    failed = next((p for p in receipt.phases(victim) if p.outcome is Outcome.FAILED), None)
    if failed is None:
        return Observation(result=ProbeResult.PASS)
    observed = failed.signature.to_failure_signature() if failed.signature else None
    if observed is not None and observed.matches(target):
        return Observation(result=ProbeResult.TARGET_FAIL, victim_signature=observed)
    return Observation(result=ProbeResult.OTHER_FAIL, victim_signature=observed)


def victim_failure(receipt: RunReceipt, victim: str) -> Observation:
    """The victim's outcome when no target is known yet, for drafting a new incident.

    The same validity rules apply. A failure is reported as ``other_fail`` with
    the observed signature, which can become the incident's target.
    """
    if not receipt.requested or receipt.requested[-1] != victim:
        raise ValueError("the victim must be the last node of the requested order")
    reason = _invalid_reason(receipt, victim, require_clean_predecessors=True)
    if reason is not None:
        return Observation(result=ProbeResult.INVALID, reason=reason)
    failed = next((p for p in receipt.phases(victim) if p.outcome is Outcome.FAILED), None)
    if failed is None:
        return Observation(result=ProbeResult.PASS)
    observed = failed.signature.to_failure_signature() if failed.signature else None
    return Observation(result=ProbeResult.OTHER_FAIL, victim_signature=observed)


def _invalid_reason(
    receipt: RunReceipt, victim: str, require_clean_predecessors: bool
) -> InvalidReason | None:
    if receipt.timed_out:
        return InvalidReason.TIMED_OUT
    if receipt.stream_error is not None:
        return InvalidReason.STREAM_ERROR
    if not receipt.completed:
        return InvalidReason.INCOMPLETE
    if receipt.collect_errors:
        return InvalidReason.COLLECTION_ERROR
    if receipt.collection is None or receipt.collection.drifted:
        return InvalidReason.DRIFT
    if receipt.actual_order != receipt.requested:
        return InvalidReason.ORDER_MISMATCH
    for predecessor in receipt.requested[:-1] if require_clean_predecessors else ():
        phases = receipt.phases(predecessor)
        if len(phases) != 3 or any(p.outcome is not Outcome.PASSED for p in phases):
            return InvalidReason.PREDECESSOR_NOT_CLEAN
    victim_phases = receipt.phases(victim)
    if not victim_phases:
        return InvalidReason.VICTIM_NOT_RUN
    if any(p.outcome in _NOT_DECISIVE for p in victim_phases):
        return InvalidReason.VICTIM_NOT_DECISIVE
    return None
