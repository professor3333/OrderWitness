"""What a model decision may say: one strict, tagged object per decision (ADR 0013).

Every name in a decision is an opaque handle issued for one job: tests are integers,
spans ``S<n>``, state handles ``H<n>`` and receipts ``E<n>``. A node ID, a path or an
``env:NAME`` written by the model never validates, so no literal model-supplied value
can reach execution.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import Field, TypeAdapter, model_validator

from orderwitness.models.base import StrictModel

MAX_ORDER = 128
MAX_EVIDENCE = 12
MAX_SPANS = 12
MAX_READ_LINES = 100
MAX_LOCATE = 20
MAX_TEXT = 200

TestHandle = Annotated[int, Field(ge=0, le=99_999)]
SpanId = Annotated[str, Field(pattern=r"^S[0-9]{1,6}$")]
StateId = Annotated[str, Field(pattern=r"^H[0-9]{1,6}$")]
EventId = Annotated[str, Field(pattern=r"^E[0-9]{1,6}$")]
BoundedText = Annotated[str, Field(max_length=MAX_TEXT)]


class Tool(StrEnum):
    LOCATE = "locate"
    READ = "read"
    PROBE = "probe"
    EVIDENCE = "evidence"
    SUBMIT = "submit"
    STOP = "stop"


class LocateKind(StrEnum):
    """What a ``locate`` query looks for in the job's code index."""

    WRITER = "writer"
    READER = "reader"
    TEST = "test"
    FIXTURE = "fixture"
    SYMBOL = "symbol"


class ProbeRecipe(StrEnum):
    """The recipes a search may ask for. Sham and transfer belong to the verifier."""

    ALONE = "alone"
    PAIR = "pair"
    RESTORE = "restore"


class EvidenceField(StrEnum):
    """The parts of a stored receipt a decision may look at again. Never raw values."""

    OUTCOME = "outcome"
    PHASE = "phase"
    SIGNATURE = "signature"
    ACTUAL_ORDER = "actual_order"
    DURATION = "duration"
    CHANGED_HANDLES = "changed_handles"


class ClaimLevel(StrEnum):
    MECHANISM = "mechanism"
    ORDER_WITNESS = "order_witness"


class StopReason(StrEnum):
    """Why a run ends without a submission."""

    INSEPARABLE = "inseparable"
    """The competing explanations cannot be separated with what remains."""
    NO_PROGRESS = "no_progress"
    BUDGET = "budget"
    NOT_REPRODUCIBLE = "not_reproducible"
    UNSUPPORTED = "unsupported"


class LocateArgs(StrictModel):
    query: str = Field(min_length=1, max_length=MAX_TEXT)
    kind: LocateKind
    limit: int = Field(ge=1, le=MAX_LOCATE)


class ReadArgs(StrictModel):
    span_id: SpanId
    offset: int = Field(ge=0, le=1_000_000)
    lines: int = Field(ge=1, le=MAX_READ_LINES)


class ProbeArgs(StrictModel):
    ordered_ids: tuple[TestHandle, ...] = Field(max_length=MAX_ORDER)
    victim_id: TestHandle
    recipe: ProbeRecipe
    handle: StateId | None = None

    @model_validator(mode="after")
    def _check_recipe(self) -> Self:
        if len(set(self.ordered_ids)) != len(self.ordered_ids):
            raise ValueError("a test may appear only once in the order")
        if self.victim_id in self.ordered_ids:
            raise ValueError("the victim runs last and is not part of ordered_ids")
        if self.recipe is ProbeRecipe.ALONE and self.ordered_ids:
            raise ValueError("the alone recipe runs only the victim: ordered_ids must be empty")
        if self.recipe is not ProbeRecipe.ALONE and not self.ordered_ids:
            raise ValueError(f"the {self.recipe} recipe needs at least one test before the victim")
        if (self.recipe is ProbeRecipe.RESTORE) != (self.handle is not None):
            raise ValueError("a state handle is given exactly when the recipe is restore")
        return self


class EvidenceArgs(StrictModel):
    event_ids: tuple[EventId, ...] = Field(min_length=1, max_length=MAX_EVIDENCE)
    fields: tuple[EvidenceField, ...] = Field(min_length=1, max_length=len(EvidenceField))


class SubmitArgs(StrictModel):
    polluter: TestHandle
    victim: TestHandle
    handle: StateId | None = None
    span_ids: tuple[SpanId, ...] = Field(max_length=MAX_SPANS)
    evidence_ids: tuple[EventId, ...] = Field(min_length=1, max_length=MAX_EVIDENCE)
    claim_level: ClaimLevel

    @model_validator(mode="after")
    def _check_claim(self) -> Self:
        if self.polluter == self.victim:
            raise ValueError("the polluter and the victim are different tests")
        if (self.claim_level is ClaimLevel.MECHANISM) != (self.handle is not None):
            raise ValueError("a mechanism claim names a state handle; an order witness names none")
        return self


class StopArgs(StrictModel):
    reason: StopReason


class _Decision(StrictModel):
    prediction: BoundedText = ""
    """What the decision expects to observe; stored, never executed."""
    evidence_ids: tuple[EventId, ...] = Field(default=(), max_length=MAX_EVIDENCE)
    short_reason: BoundedText = ""


class LocateDecision(_Decision):
    action: Literal[Tool.LOCATE]
    args: LocateArgs


class ReadDecision(_Decision):
    action: Literal[Tool.READ]
    args: ReadArgs


class ProbeDecision(_Decision):
    action: Literal[Tool.PROBE]
    args: ProbeArgs


class EvidenceDecision(_Decision):
    action: Literal[Tool.EVIDENCE]
    args: EvidenceArgs


class SubmitDecision(_Decision):
    action: Literal[Tool.SUBMIT]
    args: SubmitArgs


class StopDecision(_Decision):
    action: Literal[Tool.STOP]
    args: StopArgs


Decision = Annotated[
    LocateDecision
    | ReadDecision
    | ProbeDecision
    | EvidenceDecision
    | SubmitDecision
    | StopDecision,
    Field(discriminator="action"),
]
DECISION = TypeAdapter[Decision](Decision)


def decision_schema() -> dict[str, Any]:
    """The decision's JSON Schema: one source for a local grammar and a hosted tool."""
    return DECISION.json_schema()
