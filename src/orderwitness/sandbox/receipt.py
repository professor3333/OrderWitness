"""What one replay observed, as recorded from outside the test process."""

from __future__ import annotations

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Phase
from orderwitness.recorder.events import (
    CollectError,
    CollectionEvent,
    PhaseEvent,
    RecorderEvent,
    SessionFinish,
)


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

    @property
    def collection(self) -> CollectionEvent | None:
        return next((e for e in self.events if isinstance(e, CollectionEvent)), None)

    @property
    def collect_errors(self) -> tuple[str, ...]:
        return tuple(e.nodeid for e in self.events if isinstance(e, CollectError))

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
