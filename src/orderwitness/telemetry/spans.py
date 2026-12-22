"""Opening spans and adding events, which do nothing unless a command traces (ADR 0038).

Every span is opened here, so none records an exception's message or stack trace: a message
can hold guest output or a host path. An exception sets the span's status to error with its
class name alone.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar, Token

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode, Tracer

Value = str | bool | int | float
Attributes = Mapping[str, Value]

_TRACER: ContextVar[Tracer | None] = ContextVar("orderwitness_tracer", default=None)
_NOTHING = trace.NoOpTracer()


def install(tracer: Tracer) -> Token[Tracer | None]:
    """Trace with this tracer until the token is given back to ``uninstall``."""
    return _TRACER.set(tracer)


def uninstall(token: Token[Tracer | None]) -> None:
    _TRACER.reset(token)


def tracing() -> bool:
    return _TRACER.get() is not None


@contextmanager
def span(name: str, attributes: Attributes | None = None) -> Iterator[Span]:
    """A span around the block, a child of the current one; nothing when not tracing."""
    tracer = _TRACER.get() or _NOTHING
    with tracer.start_as_current_span(
        name, attributes=attributes, record_exception=False, set_status_on_exception=False
    ) as current:
        try:
            yield current
        except BaseException as error:
            kind = type(error).__name__
            current.set_attribute("ow.error", kind)
            current.set_status(Status(StatusCode.ERROR, kind))
            raise


def event(name: str, attributes: Attributes) -> None:
    """An event on the current span, if there is one."""
    trace.get_current_span().add_event(name, attributes)
