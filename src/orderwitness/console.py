"""Exit codes and input errors shared by the ``ow`` and ``ow-verifier`` programs."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pydantic import ValidationError

from orderwitness.telemetry.export import TraceFileError, tracing

EXIT_OK = 0
EXIT_NEGATIVE = 1
EXIT_USAGE = 2
EXIT_INFRASTRUCTURE = 3
EXIT_INTERRUPTED = 130
"""128 plus SIGINT, as a shell reports a command stopped by Ctrl-C."""


class InputError(Exception):
    """The command line or its inputs were rejected; the message says why."""


@contextmanager
def traced(path: Path | None, service: str) -> Iterator[None]:
    """Trace the command into ``path`` when one is given (ADR 0038), else run it as it is."""
    if path is None:
        yield
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise InputError(f"the trace file {path} cannot be written: {error.strerror}") from error
    try:
        with tracing(path, service):
            yield
    except TraceFileError as error:
        raise InputError(str(error)) from error


def describe(error: ValueError) -> str:
    """A concise reason for a rejected input, without pydantic's boilerplate and links."""
    if not isinstance(error, ValidationError):
        return str(error)
    reasons = []
    for detail in error.errors():
        message = str(detail["msg"]).removeprefix("Value error, ")
        location = ".".join(str(part) for part in detail["loc"])
        reasons.append(f"{location}: {message}" if location else message)
    if len(reasons) == 1:
        return reasons[0]
    return "\n".join(f"  - {reason}" for reason in reasons)
