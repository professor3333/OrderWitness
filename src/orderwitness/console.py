"""Exit codes and input errors shared by the ``ow`` and ``ow-verifier`` programs."""

from __future__ import annotations

from pydantic import ValidationError

EXIT_OK = 0
EXIT_NEGATIVE = 1
EXIT_USAGE = 2
EXIT_INFRASTRUCTURE = 3


class InputError(Exception):
    """The command line or its inputs were rejected; the message says why."""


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
