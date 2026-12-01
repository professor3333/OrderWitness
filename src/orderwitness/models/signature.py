"""Normalized failure signatures and how two failures are judged to be the same."""

from __future__ import annotations

import hashlib
import re
from typing import Annotated

from pydantic import AfterValidator

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Phase

_EXCEPTION_TYPE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\.(<locals>|[A-Za-z_][A-Za-z0-9_]*))*")
_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


def _check_exception_type(value: str) -> str:
    if len(value) > 200 or not _EXCEPTION_TYPE.fullmatch(value):
        raise ValueError(
            "exception_type must be a dotted Python name such as builtins.AssertionError"
        )
    return value


def _check_location(value: str) -> str:
    path, sep, line = value.rpartition(":")
    if not sep or not path or not line.isdecimal() or int(line) < 1:
        raise ValueError("location must be 'relative/path.py:LINE' with LINE >= 1")
    if path.startswith("/") or ".." in path.split("/"):
        raise ValueError("location path must be relative to the project root, without '..'")
    if len(value) > 512 or any(ch in path for ch in ("\\", ":", "\x00", "\n", "\r")):
        raise ValueError("location path contains a forbidden character or is too long")
    return value


def _check_fingerprint(value: str) -> str:
    if not _SHA256_HEX.fullmatch(value):
        raise ValueError("message_fingerprint must be a lowercase SHA-256 hex digest")
    return value


ExceptionType = Annotated[str, AfterValidator(_check_exception_type)]
Location = Annotated[str, AfterValidator(_check_location)]
Fingerprint = Annotated[str, AfterValidator(_check_fingerprint)]


class FailureSignature(StrictModel):
    """Normalized fingerprint of one failure.

    Two failures match when phase, exception type and location agree. The
    location is the innermost traceback frame inside the project, as
    ``path:line`` relative to the project root, so it is stable across machines
    and interpreter installs.

    ``message_fingerprint`` is evidence for the reviewer, not part of the match:
    assertion messages often embed the polluting value, which legitimately differs
    between a polluter run and a transfer run. Matching is never relaxed beyond
    these three fields.
    """

    phase: Phase
    exception_type: ExceptionType
    location: Location
    message_fingerprint: Fingerprint | None = None

    @property
    def match_key(self) -> tuple[Phase, str, str]:
        return (self.phase, self.exception_type, self.location)

    @property
    def signature_id(self) -> str:
        """Short stable identifier of the match key (first 12 hex digits of its SHA-256)."""
        canonical = "\x1f".join(self.match_key)
        return hashlib.sha256(canonical.encode()).hexdigest()[:12]

    def matches(self, other: FailureSignature) -> bool:
        return self.match_key == other.match_key
