"""Typed views of the ledger's rows. The database is the authority; these are read from it."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any

from pydantic import Field

from orderwitness.ledger.budget import DEFAULT_BUDGET, Budget, Charge
from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Verdict


class RunPhase(StrEnum):
    """Where a run is in its lifecycle."""

    QUEUED = "queued"
    PREPARING = "preparing"
    EXPLORING = "exploring"
    VERIFYING = "verifying"
    REVIEW = "review"
    INCONCLUSIVE = "inconclusive"
    CLOSED = "closed"


ADVANCES: dict[RunPhase, frozenset[RunPhase]] = {
    RunPhase.QUEUED: frozenset({RunPhase.PREPARING}),
    RunPhase.PREPARING: frozenset({RunPhase.EXPLORING, RunPhase.INCONCLUSIVE}),
    RunPhase.EXPLORING: frozenset({RunPhase.VERIFYING, RunPhase.INCONCLUSIVE}),
    RunPhase.VERIFYING: frozenset({RunPhase.REVIEW, RunPhase.INCONCLUSIVE}),
    RunPhase.REVIEW: frozenset(),
    RunPhase.INCONCLUSIVE: frozenset(),
    RunPhase.CLOSED: frozenset(),
}
"""The phase changes a worker may make; closing is separate, because it records a verdict."""

CLOSING_VERDICTS: dict[RunPhase, frozenset[Verdict]] = {
    RunPhase.REVIEW: frozenset({Verdict.MECHANISM_SUPPORTED, Verdict.ORDER_WITNESS_ONLY}),
    RunPhase.INCONCLUSIVE: frozenset({Verdict.INCONCLUSIVE, Verdict.UNSUPPORTED}),
}
"""Verdicts that close a run from the phase that reached them."""

ANYTIME_VERDICTS = frozenset({Verdict.CANCELLED, Verdict.STALE, Verdict.POLICY_DENIED})
"""Verdicts that may close a run from any open phase."""


def canonical_json(value: Any) -> str:
    """One spelling per value: sorted keys, no spaces, so equal payloads have equal digests."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def semantic_job_key(*, repository: str, sha: str, incident_digest: str, policy: str) -> str:
    """The key a duplicated submission or webhook delivery must map to the same run by."""
    return digest(
        canonical_json(
            {"repository": repository, "sha": sha, "incident": incident_digest, "policy": policy}
        )
    )


class Admission(StrictModel):
    """What a run is bound to. None of it changes after admission."""

    tenant: str = Field(min_length=1)
    job_key: str = Field(min_length=1)
    task_hash: str = Field(min_length=1)
    source_sha: str = Field(min_length=1)
    image: str = Field(min_length=1)
    policy_hash: str = Field(min_length=1)
    budget: Budget = DEFAULT_BUDGET


class RunState(StrictModel):
    """One run, as the ledger last committed it."""

    run_id: str
    tenant: str
    job_key: str
    task_hash: str
    source_sha: str
    image: str
    policy_hash: str
    phase: RunPhase
    verdict: Verdict | None
    fence: int
    lease_owner: str | None
    lease_until_ms: int | None
    admitted_ms: int
    deadline_ms: int
    """Absolute wall-clock time, fixed at admission."""
    search_deadline_ms: int
    """Absolute; after it, only the verifier's reserve remains."""
    limits: Charge
    spent: Charge
    reserved: Charge
    last_seq: int

    @property
    def remaining(self) -> Charge:
        return self.limits - self.spent - self.reserved


CANCEL_REASON_MAX = 500
"""The longest reason a cancellation request may give, in characters."""


class Cancellation(StrictModel):
    """A request to stop a run, which anyone may record without its lease (ADR 0027)."""

    run_id: str
    requested_ms: int
    fence: int
    """The run's fence when the request was recorded: which worker it was meant to stop."""
    reason: str = Field(min_length=1, max_length=CANCEL_REASON_MAX)

    def closing_reason(self) -> str:
        """What the run's closing event says, so the event names the request it honoured."""
        return f"cancellation requested at {self.requested_ms}: {self.reason}"


class Lease(StrictModel):
    """A worker's claim on a run. Only the holder of the run's current fence may write."""

    run_id: str
    worker: str = Field(min_length=1)
    fence: int = Field(ge=1)
    until_ms: int


class AttemptKind(StrEnum):
    """What an attempt pays for."""

    DECISION = "decision"
    """One model call."""
    PROBE = "probe"
    """One replay in a fresh guest."""
    READ = "read"
    """One read-only tool call."""


class AttemptState(StrEnum):
    """reserved -> dispatched -> committed or lost; or reserved -> released."""

    RESERVED = "reserved"
    """Worst case held; this row is the durable outbox. Nothing has started."""
    DISPATCHED = "dispatched"
    """Recorded before the effect starts, so it may have run."""
    COMMITTED = "committed"
    """Its receipt was recorded, once; the actual cost is spent."""
    RELEASED = "released"
    """Never dispatched; the reservation was returned."""
    LOST = "lost"
    """Dispatched, but no receipt came back; the worst case is spent."""


OPEN_ATTEMPT_STATES = frozenset({AttemptState.RESERVED, AttemptState.DISPATCHED})

RESERVING_PHASES = frozenset({RunPhase.PREPARING, RunPhase.EXPLORING})
"""Phases in which a worker may spend: confirming the incident, then searching."""


def shape_error(kind: AttemptKind, worst: Charge) -> str | None:
    """Why ``worst`` cannot be the cost of one ``kind`` action, or None if it can."""
    tokens = worst.input_tokens or worst.output_tokens or worst.api_microusd
    if kind is AttemptKind.PROBE:
        ok = worst.executions == 1 and worst.tool_calls == 1 and not worst.decisions and not tokens
    elif kind is AttemptKind.READ:
        ok = worst.tool_calls == 1 and not worst.executions and not worst.decisions and not tokens
    else:
        ok = worst.decisions == 1 and not worst.executions and not worst.tool_calls
    return None if ok else f"{worst.model_dump()} is not the cost of one {kind.value}"


class Attempt(StrictModel):
    """One reserved action and how it settled."""

    key: str
    """The dispatch key: derived from the run, the step and the action, so a retry finds it."""
    run_id: str
    kind: AttemptKind
    action_digest: str
    state: AttemptState
    fence: int
    """The fence it was reserved under."""
    worst: Charge
    actual: Charge | None
    """What it was charged: the receipt's cost if committed, the worst case if lost."""
    receipt_digest: str | None
    reserved_ms: int
    dispatched_ms: int | None
    settled_ms: int | None


class EventKind(StrEnum):
    ADMITTED = "admitted"
    LEASE_CLAIMED = "lease_claimed"
    PHASE_CHANGED = "phase_changed"
    RESERVED = "reserved"
    DISPATCHED = "dispatched"
    COMMITTED = "committed"
    RELEASED = "released"
    LOST = "lost"
    CLOSED = "closed"


class LedgerEvent(StrictModel):
    """One appended event. Events are never updated or deleted."""

    run_id: str
    seq: int
    kind: EventKind
    fence: int
    attempt_key: str | None
    payload: str
    """Canonical JSON."""
    payload_digest: str
    at_ms: int

    def data(self) -> Any:
        return json.loads(self.payload)
