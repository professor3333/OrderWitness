"""What a model may see of one replay: outcomes and handles, never node IDs, paths or values.

An observation is derived from a stored receipt alone, so the probe and evidence tools show
the same thing for the same receipt, and a resumed run shows it again unchanged. Guest
output is untrusted: only typed, validated fields cross into an observation. The output
tail, assertion messages, source locations and captured values never do.

Whether a probe was paid for or answered from a receipt committed earlier is the ledger's
record, not the model's: a replayed job must show the model exactly what it saw the first
time, or it would ask something new, and pay for it. How long a replay took stays out for
the same reason: it is the one part of an observation that differs between two fresh runs of
the same job, and it changed what a model chose (ADR 0022).
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from pydantic import Field, ValidationError

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Phase, ProbeResult
from orderwitness.models.handle import StateHandle, is_placebo
from orderwitness.models.signature import ExceptionType, FailureSignature
from orderwitness.probe.classify import InvalidReason, classify
from orderwitness.sandbox.receipt import RunReceipt
from orderwitness.tools.actions import EventId, EvidenceField, StateId, TestHandle
from orderwitness.tools.handles import HandleTable


class Observed(StrictModel):
    """One replay: what the model may see of it, and the time it took, which only reports show."""

    event: EventId
    """The receipt's handle, which a later decision may cite as evidence."""
    outcome: ProbeResult
    invalid_reason: InvalidReason | None = None
    actual_order: tuple[TestHandle, ...]
    """The tests whose setup ran, in that order, as this job's handles."""
    unexpected_nodes: int = Field(default=0, ge=0)
    """Tests that ran but were never issued a handle for this job."""
    failure_phase: Phase | None = None
    exception_type: ExceptionType | None = None
    """The victim's normalized exception type, a dotted Python name; never its message."""
    duration_ms: int = Field(ge=0)
    """For the job's report alone; :func:`render` leaves it out."""
    restored: StateId | None = None
    restore_changed: bool | None = None
    """Whether the restore found the handle changed when it reached the victim."""
    changed: tuple[StateId, ...] | None = None
    """On an observing replay, the attribute handles issued for what changed (ADR 0020)."""


FIELDS: dict[EvidenceField, tuple[str, ...]] = {
    EvidenceField.OUTCOME: ("outcome", "invalid_reason"),
    EvidenceField.PHASE: ("failure_phase",),
    EvidenceField.SIGNATURE: ("failure_phase", "exception_type"),
    EvidenceField.ACTUAL_ORDER: ("actual_order", "unexpected_nodes"),
    EvidenceField.CHANGED_HANDLES: ("restored", "restore_changed", "changed"),
}
"""The parts of an observation each evidence field names."""
UNSHOWN = frozenset({"duration_ms"})
"""The parts of an observation no model is shown."""


def observe(
    receipt: RunReceipt,
    *,
    event: str,
    target: FailureSignature,
    handles: HandleTable,
) -> Observed:
    """Classify the victim, the last requested test, and keep only what a model may see.

    Earlier tests may fail without making the replay invalid, as in polluter search: a
    prefix can hold other order-dependent tests that say nothing about this victim.
    """
    victim = receipt.requested[-1]
    judged = classify(receipt, victim, target, require_clean_predecessors=False)
    ran = [handles.issued_test(nodeid) for nodeid in receipt.actual_order]
    failed = judged.victim_signature
    restore = next(
        (e for e in receipt.interventions if e.mode == "restore" and e.node == victim), None
    )
    seen = receipt.observation
    changed = None
    if seen is not None and seen.node == victim:
        issued = (handles.issued_state(handle) for handle in seen.handles)
        changed = tuple(handle for handle in issued if handle is not None)
    return Observed(
        event=event,
        outcome=judged.result,
        invalid_reason=judged.reason,
        actual_order=tuple(handle for handle in ran if handle is not None),
        unexpected_nodes=sum(handle is None for handle in ran),
        failure_phase=None if failed is None else failed.phase,
        exception_type=None if failed is None else failed.exception_type,
        duration_ms=receipt.wall_ms,
        restored=None if restore is None else _issued(handles, restore.kind, restore.name),
        restore_changed=None if restore is None else restore.changed,
        changed=changed,
    )


def issue_observed(receipt: RunReceipt, *, target: FailureSignature, handles: HandleTable) -> None:
    """Issue a handle for each attribute an observing replay saw change (ADR 0020).

    Only a replay that reproduced the target failure counts: if observing changed the
    outcome, what it saw explains nothing, and nothing is issued. Names were checked when
    the stream was parsed; the placebo is never issued.
    """
    seen = receipt.observation
    victim = receipt.requested[-1]
    if seen is None or seen.node != victim:
        return
    judged = classify(receipt, victim, target, require_clean_predecessors=False)
    if judged.result is not ProbeResult.TARGET_FAIL:
        return
    for handle in seen.handles:
        if not is_placebo(handle):
            handles.state(handle)


def render(observed: Observed, fields: Iterable[EvidenceField] | None = None) -> dict[str, Any]:
    """What a model is shown, as JSON data, or only the event and the parts ``fields`` name."""
    data = observed.model_dump(mode="json", exclude=set(UNSHOWN))
    if fields is not None:
        keep = {"event"}.union(*(FIELDS[field] for field in fields))
        data = {key: value for key, value in data.items() if key in keep}
    return {key: value for key, value in data.items() if value is not None}


def to_text(data: Any) -> str:
    """One canonical spelling, so the same observation is always the same text."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"))


def _issued(handles: HandleTable, kind: str, name: str) -> str | None:
    try:
        handle = StateHandle.model_validate({"kind": kind, "name": name})
    except ValidationError:
        return None
    return handles.issued_state(handle)
