"""Shared-state handles that the mechanism arms restore, transfer and capture."""

from __future__ import annotations

import re
from typing import Literal, Self

from pydantic import ValidationInfo, field_validator

from orderwitness.models.base import StrictModel
from orderwitness.models.incident import looks_like_credential

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
_DOTTED = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
_ATTR = re.compile(rf"(?P<module>{_DOTTED}):(?P<qualname>{_DOTTED})")
_MAX_ATTR_CHARS = 256
SHAM_PLACEBO_NAME = "OW_SHAM_PLACEBO"
RECORDER_MODULE = "ow_recorder"
"""The in-guest recorder's module name; it holds the attribute placebo and is never a target."""


class StateHandle(StrictModel):
    """One piece of shared state, written ``env:NAME`` or ``attr:MODULE:QUALNAME``.

    ``env`` is an environment variable. ``attr`` is an attribute of an imported module, or of
    a class or object reached from it by a dotted path, whose value is plain JSON data (ADR
    0011). Captured values can be sensitive, so names that look like credentials are
    rejected. Values themselves never appear in a handle or a report.
    """

    kind: Literal["env", "attr"]
    name: str

    @field_validator("name")
    @classmethod
    def _check_name(cls, name: str, info: ValidationInfo) -> str:
        if info.data.get("kind") == "attr":
            if _ATTR.fullmatch(name) is None or len(name) > _MAX_ATTR_CHARS:
                shape = "attribute handle must look like MODULE:QUALNAME"
                raise ValueError(f"{shape}: {name!r}")
            parts = re.split(r"[.:]", name)
        else:
            if not _NAME.fullmatch(name):
                raise ValueError(f"handle name must be an identifier: {name!r}")
            parts = [name]
        for part in parts:
            if looks_like_credential(part):
                raise ValueError(f"handle name looks like a credential: {name!r}")
        return name

    @classmethod
    def parse(cls, text: str) -> Self:
        """Parse a user-supplied handle. The sham's placebos are not valid targets."""
        kind, sep, name = text.partition(":")
        if not sep or kind not in ("env", "attr"):
            shapes = "env:NAME or attr:MODULE:QUALNAME"
            raise ValueError(f"handle must look like {shapes}, got {text!r}")
        handle = cls.model_validate({"kind": kind, "name": name})
        if handle.kind == "env" and handle.name == SHAM_PLACEBO_NAME:
            raise ValueError(f"{SHAM_PLACEBO_NAME} is reserved for the sham arm")
        if handle.kind == "attr" and handle.name.split(":", 1)[0] == RECORDER_MODULE:
            raise ValueError(f"the {RECORDER_MODULE} module is reserved for the recorder")
        return handle

    def __str__(self) -> str:
        return f"{self.kind}:{self.name}"


PLACEBO = StateHandle(kind="env", name=SHAM_PLACEBO_NAME)
"""The predeclared inert key the sham arm restores; nothing in a project should touch it."""

ATTR_PLACEBO = StateHandle(kind="attr", name=f"{RECORDER_MODULE}:{SHAM_PLACEBO_NAME}")
"""The inert attribute the sham arm restores for an attribute handle: a dict in the recorder."""


def placebo_for(handle: StateHandle) -> StateHandle:
    """The sham's placebo of the same kind, so the sham runs the same instrumentation."""
    return ATTR_PLACEBO if handle.kind == "attr" else PLACEBO


def is_placebo(handle: StateHandle) -> bool:
    return handle in (PLACEBO, ATTR_PLACEBO)
