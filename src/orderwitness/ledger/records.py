"""Typed views of the ledger's rows. The database is the authority; these are read from it."""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any, Self

from pydantic import Field, model_validator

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


DELIVERY_REASON_MAX = 300
"""The longest reason an intake answer may give, in characters."""

DELIVERY_ID_PATTERN = (
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
"""A delivery ID is the GUID GitHub sends in ``X-GitHub-Delivery``, and keeps on redelivery."""


class DeliveryAnswer(StrEnum):
    """How intake answered a webhook delivery (ADR 0031)."""

    RECORDED = "recorded"
    IGNORED = "ignored"
    REFUSED = "refused"


class IntakeCode(StrEnum):
    """Why intake answered a delivery as it did. The answer follows from the code."""

    RECORDED = "recorded"
    PING = "ping"
    NOT_A_FAILURE = "not_a_failure"
    ALREADY_RECORDED = "already_recorded"
    TOO_LARGE = "too_large"
    MISSING_HEADER = "missing_header"
    BAD_DELIVERY_ID = "bad_delivery_id"
    BAD_SIGNATURE = "bad_signature"
    MALFORMED = "malformed"
    NOT_ALLOWED = "not_allowed"
    WRONG_REPOSITORY = "wrong_repository"
    UNSUPPORTED_EVENT = "unsupported_event"
    FORK = "fork"
    BAD_SHA = "bad_sha"
    CONFLICT = "conflict"

    @property
    def answer(self) -> DeliveryAnswer:
        if self is IntakeCode.RECORDED:
            return DeliveryAnswer.RECORDED
        if self in _IGNORING:
            return DeliveryAnswer.IGNORED
        return DeliveryAnswer.REFUSED


_IGNORING = frozenset(
    {
        IntakeCode.PING,
        IntakeCode.NOT_A_FAILURE,
        IntakeCode.ALREADY_RECORDED,
        IntakeCode.UNSUPPORTED_EVENT,
    }
)

UNSTORED = frozenset(
    {
        IntakeCode.TOO_LARGE,
        IntakeCode.MISSING_HEADER,
        IntakeCode.BAD_DELIVERY_ID,
        IntakeCode.BAD_SIGNATURE,
        IntakeCode.CONFLICT,
    }
)
"""Answers given before a delivery is stored, or instead of storing it: never in the ledger."""


class Delivery(StrictModel):
    """A signed webhook delivery and the answer intake gave it (ADR 0031).

    The ledger keeps the body's digest, never the body. A recorded delivery names the
    failed workflow run attempt it reports, on one commit of one repository.
    """

    installation: int = Field(ge=1)
    delivery_id: str = Field(pattern=DELIVERY_ID_PATTERN)
    received_ms: int = Field(ge=0)
    event: str = Field(min_length=1, max_length=64)
    body_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    code: IntakeCode
    reason: str = Field(min_length=1, max_length=DELIVERY_REASON_MAX)
    repository_id: int | None = Field(default=None, ge=1)
    sha: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    workflow_run_id: int | None = Field(default=None, ge=1)
    run_attempt: int | None = Field(default=None, ge=1)

    @property
    def answer(self) -> DeliveryAnswer:
        return self.code.answer

    @model_validator(mode="after")
    def _a_recording_names_its_run(self) -> Self:
        if self.code in UNSTORED:
            raise ValueError(f"a {self.code} answer is never stored")
        named = (self.repository_id, self.sha, self.workflow_run_id, self.run_attempt)
        if self.code is IntakeCode.RECORDED and None in named:
            raise ValueError("a recorded delivery names its repository, commit, run and attempt")
        return self


class FetchCode(StrEnum):
    """What fetching a recorded delivery's stream gave (ADR 0034)."""

    CAPTURED = "captured"
    # The stream was fetched but gave no incident (ADR 0033).
    MISSING_WORKER_ORDER = "missing_worker_order"
    MALFORMED_STREAM = "malformed_stream"
    INCOMPLETE = "incomplete"
    COLLECTION_ERROR = "collection_error"
    NO_FAILURE = "no_failure"
    FIRST_TEST = "first_test"
    NO_SIGNATURE = "no_signature"
    PREDECESSOR_NOT_CLEAN = "predecessor_not_clean"
    INVALID_INCIDENT = "invalid_incident"
    # The stream was not fetched.
    NO_ARTIFACT = "no_artifact"
    AMBIGUOUS = "ambiguous"
    WRONG_RUN = "wrong_run"
    TOO_LARGE = "too_large"
    BAD_ARCHIVE = "bad_archive"
    REFUSED = "refused"


NOT_READ = frozenset(
    {
        FetchCode.NO_ARTIFACT,
        FetchCode.AMBIGUOUS,
        FetchCode.WRONG_RUN,
        FetchCode.TOO_LARGE,
        FetchCode.BAD_ARCHIVE,
        FetchCode.REFUSED,
    }
)
"""Outcomes reached before a stream could be read, so none has a stream digest."""


class Fetch(StrictModel):
    """The one fetch of a recorded delivery's stream, and what it gave."""

    installation: int = Field(ge=1)
    delivery_id: str = Field(pattern=DELIVERY_ID_PATTERN)
    fetched_ms: int = Field(ge=0)
    code: FetchCode
    reason: str = Field(min_length=1, max_length=DELIVERY_REASON_MAX)
    status: int | None = Field(default=None, ge=100, le=599)
    """GitHub's status code, for a refusal."""
    stream_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    incident_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _digests_match_the_code(self) -> Self:
        if (self.stream_sha256 is None) != (self.code in NOT_READ):
            raise ValueError("a fetch has a stream digest exactly when its stream was read")
        if (self.incident_digest is None) != (self.code is not FetchCode.CAPTURED):
            raise ValueError("a fetch has an incident digest exactly when it captured one")
        if (self.status is None) != (self.code is not FetchCode.REFUSED):
            raise ValueError("a fetch has a status code exactly when GitHub refused it")
        return self


class SnapshotCode(StrEnum):
    """What one attempt to snapshot a commit's source gave (ADR 0036)."""

    SNAPSHOTTED = "snapshotted"
    WRONG_COMMIT = "wrong_commit"
    TOO_LARGE = "too_large"
    BAD_ARCHIVE = "bad_archive"
    REFUSED = "refused"


class Snapshot(StrictModel):
    """One attempt to snapshot the source of a captured delivery's commit."""

    sequence: int = Field(ge=1)
    repository_id: int = Field(ge=1)
    sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    installation: int = Field(ge=1)
    attempted_ms: int = Field(ge=0)
    code: SnapshotCode
    reason: str = Field(min_length=1, max_length=DELIVERY_REASON_MAX)
    status: int | None = Field(default=None, ge=100, le=599)
    """GitHub's status code, for a refusal."""
    tree_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    files: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _tree_matches_the_code(self) -> Self:
        snapshotted = self.code is SnapshotCode.SNAPSHOTTED
        if (self.tree_sha256 is None) == snapshotted or (self.files is None) == snapshotted:
            raise ValueError("a snapshot has a tree digest and file count exactly when it was made")
        if (self.status is None) != (self.code is not SnapshotCode.REFUSED):
            raise ValueError("a snapshot has a status code exactly when GitHub refused it")
        return self


REPOSITORY_NAME_PATTERN = r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$"
COMMIT_PATTERN = r"^[0-9a-f]{40}$"
APPROVER_MAX = 200
MAX_APPROVAL_MS = 7 * 24 * 3600 * 1000
"""An approval to publish lasts at most 7 days (ADR 0035)."""


class Approval(StrictModel):
    """The owner's approval to post one exact check on one commit, until it expires."""

    sequence: int = Field(ge=1)
    """Given by the ledger, in the order approvals were recorded."""
    check_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    repository: str = Field(pattern=REPOSITORY_NAME_PATTERN)
    sha: str = Field(pattern=COMMIT_PATTERN)
    approver: str = Field(min_length=1, max_length=APPROVER_MAX, pattern=r"^[^\x00-\x1f\x7f]+$")
    approved_ms: int = Field(ge=0)
    expires_ms: int

    @model_validator(mode="after")
    def _lasts_at_most_a_week(self) -> Self:
        if not self.approved_ms < self.expires_ms <= self.approved_ms + MAX_APPROVAL_MS:
            raise ValueError("an approval expires after it is given and within 7 days")
        return self

    def in_force(self, now_ms: int) -> bool:
        return self.approved_ms <= now_ms < self.expires_ms


class PublicationState(StrEnum):
    DISPATCHED = "dispatched"
    """Recorded before the request was sent: GitHub may or may not have the check."""
    PUBLISHED = "published"
    """GitHub has the check; it is never posted again."""


class Publication(StrictModel):
    """One check posted, or about to be posted, to GitHub."""

    check_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    repository: str = Field(pattern=REPOSITORY_NAME_PATTERN)
    repository_id: int = Field(ge=1)
    sha: str = Field(pattern=COMMIT_PATTERN)
    state: PublicationState
    dispatched_ms: int = Field(ge=0)
    approval: int | None = Field(default=None, ge=1)
    """The approval in force when it was recorded as published."""
    check_run_id: int | None = Field(default=None, ge=1)
    html_url: str | None = Field(default=None, max_length=500, pattern=r"^https://")
    published_ms: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _published_with_its_run(self) -> Self:
        recorded = (self.approval, self.check_run_id, self.published_ms)
        published = self.state is PublicationState.PUBLISHED
        if published != all(field is not None for field in recorded):
            raise ValueError("a published check has its approval, run ID and time, and only then")
        if self.html_url is not None and not published:
            raise ValueError("only a published check has a URL")
        return self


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
