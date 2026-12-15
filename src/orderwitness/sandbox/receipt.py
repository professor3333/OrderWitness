"""What one replay observed, as recorded from outside the test process."""

from __future__ import annotations

from typing import TYPE_CHECKING, Self

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Phase
from orderwitness.recorder.events import (
    CollectError,
    CollectionEvent,
    InterventionEvent,
    ObservationEvent,
    PhaseEvent,
    RecorderEvent,
    SessionFinish,
)

if TYPE_CHECKING:
    from orderwitness.sandbox.command import GuestSession


class RunReceipt(StrictModel):
    """Immutable record of a single fresh-process run of an exact node order."""

    requested: tuple[str, ...]
    events: tuple[RecorderEvent, ...]
    exit_code: int | None
    timed_out: bool
    wall_ms: int
    output_tail: str
    output_truncated: bool
    stream_error: str | None = None
    image: str | None = None
    """Content-addressed ID of the guest image, when the run used one."""

    @classmethod
    def from_session(cls, requested: tuple[str, ...], session: GuestSession) -> Self:
        run = session.execution
        return cls(
            requested=requested,
            events=session.events,
            exit_code=run.exit_code,
            timed_out=run.timed_out,
            wall_ms=run.wall_ms,
            output_tail=run.output_tail,
            output_truncated=run.output_truncated,
            stream_error=session.stream_error,
            image=session.image,
        )

    @property
    def collection(self) -> CollectionEvent | None:
        return next((e for e in self.events if isinstance(e, CollectionEvent)), None)

    @property
    def collect_errors(self) -> tuple[str, ...]:
        return tuple(e.nodeid for e in self.events if isinstance(e, CollectError))

    @property
    def interventions(self) -> tuple[InterventionEvent, ...]:
        return tuple(e for e in self.events if isinstance(e, InterventionEvent))

    @property
    def observation(self) -> ObservationEvent | None:
        """The attributes observed to change before a node, when the run asked for it."""
        return next((e for e in self.events if isinstance(e, ObservationEvent)), None)

    @property
    def actual_order(self) -> tuple[str, ...]:
        """Node IDs in the order their setup phase actually ran."""
        return tuple(
            e.nodeid for e in self.events if isinstance(e, PhaseEvent) and e.when is Phase.SETUP
        )

    @property
    def completed(self) -> bool:
        """The session ran to its end and left a well-formed stream."""
        return (
            not self.timed_out
            and self.stream_error is None
            and bool(self.events)
            and isinstance(self.events[-1], SessionFinish)
        )

    def phases(self, nodeid: str) -> tuple[PhaseEvent, ...]:
        return tuple(e for e in self.events if isinstance(e, PhaseEvent) and e.nodeid == nodeid)


class CollectionResult(StrictModel):
    """The node IDs pytest collected in the guest, in its natural order, without running them."""

    nodeids: tuple[str, ...]
    collect_errors: tuple[str, ...]
    exit_code: int | None
    timed_out: bool
    wall_ms: int
    output_tail: str
    output_truncated: bool
    stream_error: str | None = None
    image: str | None = None

    @classmethod
    def from_session(cls, session: GuestSession) -> Self:
        collection = next((e for e in session.events if isinstance(e, CollectionEvent)), None)
        run = session.execution
        return cls(
            nodeids=collection.selected if collection is not None else (),
            collect_errors=tuple(e.nodeid for e in session.events if isinstance(e, CollectError)),
            exit_code=run.exit_code,
            timed_out=run.timed_out,
            wall_ms=run.wall_ms,
            output_tail=run.output_tail,
            output_truncated=run.output_truncated,
            stream_error=session.stream_error,
            image=session.image,
        )

    @property
    def complete(self) -> bool:
        """Every collector succeeded and at least one test was found."""
        return (
            self.exit_code == 0
            and not self.timed_out
            and self.stream_error is None
            and not self.collect_errors
            and bool(self.nodeids)
        )
