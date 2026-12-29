"""Controller-side parsing of the recorder's JSON-lines event stream.

The stream comes from inside the test guest and is therefore untrusted: it is
size-capped, every line is validated against a strict schema, and sequence
numbers must be contiguous from 1 with exactly one leading ``session_start``.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import (
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    SerializerFunctionWrapHandler,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_serializer,
)

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Outcome, Phase
from orderwitness.models.handle import RECORDER_MODULE, StateHandle
from orderwitness.models.signature import (
    ExceptionType,
    FailureSignature,
    Fingerprint,
    Location,
)

MAX_STREAM_BYTES = 4 * 1024 * 1024
MAX_OBSERVED_NAMES = 64
"""The recorder reports at most this many changed attributes, and flags a longer list."""


class EventStreamError(ValueError):
    """The recorder stream is malformed, oversized or out of sequence."""


class RecordedSignature(StrictModel):
    """A failure signature as recorded; ``location`` is absent when no project frame failed."""

    phase: Phase
    exception_type: ExceptionType
    location: Location | None
    message_fingerprint: Fingerprint

    def to_failure_signature(self) -> FailureSignature | None:
        if self.location is None:
            return None
        return FailureSignature(
            phase=self.phase,
            exception_type=self.exception_type,
            location=self.location,
            message_fingerprint=self.message_fingerprint,
        )


class SessionStart(StrictModel):
    event: Literal["session_start"]
    seq: int
    recorder_version: Literal[1]
    python: str
    pytest: str
    hash_seed: str | None
    plugins: tuple[tuple[str, str], ...]
    source_roots: tuple[str, ...] = ()
    """Project directories the interpreter started with on its import path, besides the root."""
    distributions: tuple[str, ...] = ()
    """The project's own packages, each ``NAME==VERSION``, as installed for the run."""

    @model_serializer(mode="wrap")
    def _omit_empty_lists(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """Omit empty lists, as the recorder does, so earlier receipts keep their digests."""
        data: dict[str, Any] = handler(self)
        if not self.source_roots:
            data.pop("source_roots", None)
        if not self.distributions:
            data.pop("distributions", None)
        return data


class CollectionEvent(StrictModel):
    event: Literal["collection"]
    seq: int
    collected: int
    requested: tuple[str, ...] | None
    selected: tuple[str, ...]
    missing: tuple[str, ...]
    duplicates: tuple[str, ...]

    @property
    def drifted(self) -> bool:
        return bool(self.missing or self.duplicates)


class CollectError(StrictModel):
    event: Literal["collect_error"]
    seq: int
    nodeid: str


class PhaseEvent(StrictModel):
    event: Literal["phase"]
    seq: int
    nodeid: str
    when: Phase
    outcome: Outcome
    duration: float
    signature: RecordedSignature | None


class InterventionEvent(StrictModel):
    """A state intervention the recorder applied or captured. Values are never recorded."""

    event: Literal["intervention"]
    seq: int
    mode: Literal["restore", "transfer", "capture"]
    kind: Literal["env", "attr"]
    name: str
    node: str
    changed: bool


class ObservationEvent(StrictModel):
    """Which project attributes changed before ``node``, by name only (ADR 0020).

    The guest is untrusted, so every name must be a valid, non-credential attribute handle,
    and the list must be sorted and unique as the recorder writes it. No value, digest or
    type is ever part of the event.
    """

    event: Literal["observation"]
    seq: int
    node: str
    changed: tuple[str, ...] = Field(max_length=MAX_OBSERVED_NAMES)
    report_truncated: bool
    observed: NonNegativeInt
    snapshot_truncated: bool
    skipped: NonNegativeInt
    withheld: NonNegativeInt
    unreachable: NonNegativeInt
    """Attributes whose module or owner was gone by the boundary: no restore could reach them."""
    late_modules: NonNegativeInt
    snapshot_s: NonNegativeFloat
    compare_s: NonNegativeFloat
    retained_bytes: NonNegativeInt

    @field_validator("changed")
    @classmethod
    def _check_changed(cls, changed: tuple[str, ...]) -> tuple[str, ...]:
        if list(changed) != sorted(set(changed)):
            raise ValueError("changed names must be sorted and unique")
        for name in changed:
            StateHandle(kind="attr", name=name)
            if name.split(":", 1)[0] == RECORDER_MODULE:
                raise ValueError("the recorder's own module is never observed")
        return changed

    @property
    def handles(self) -> tuple[StateHandle, ...]:
        """The changed attributes as state handles, in the recorder's sorted order."""
        return tuple(StateHandle(kind="attr", name=name) for name in self.changed)


class SessionFinish(StrictModel):
    event: Literal["session_finish"]
    seq: int
    exitstatus: int


RecorderEvent = Annotated[
    SessionStart
    | CollectionEvent
    | CollectError
    | PhaseEvent
    | InterventionEvent
    | ObservationEvent
    | SessionFinish,
    Field(discriminator="event"),
]

_EVENT = TypeAdapter[RecorderEvent](RecorderEvent)


def parse_events(raw: bytes, *, max_bytes: int = MAX_STREAM_BYTES) -> tuple[RecorderEvent, ...]:
    """Validate a complete event stream. A stream cut short by a kill is still valid."""
    if len(raw) > max_bytes:
        raise EventStreamError(f"event stream exceeds {max_bytes} bytes")
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise EventStreamError("event stream is not UTF-8") from error

    events: list[RecorderEvent] = []
    for number, line in enumerate(lines, start=1):
        try:
            events.append(_EVENT.validate_json(line))
        except ValidationError as error:
            raise EventStreamError(f"line {number} is not a valid recorder event") from error

    if not events:
        raise EventStreamError("event stream is empty")
    if [event.seq for event in events] != list(range(1, len(events) + 1)):
        raise EventStreamError("sequence numbers are not contiguous from 1")
    if not isinstance(events[0], SessionStart):
        raise EventStreamError("stream must begin with session_start")
    if sum(isinstance(event, SessionStart) for event in events) != 1:
        raise EventStreamError("stream must contain exactly one session_start")
    finishes = [i for i, event in enumerate(events) if isinstance(event, SessionFinish)]
    if finishes and finishes != [len(events) - 1]:
        raise EventStreamError("session_finish must be the single last event")
    return tuple(events)
