"""Shared-state handles that the mechanism arms restore, transfer and capture."""

from __future__ import annotations

import re
from typing import Annotated, Literal, Self

from pydantic import AfterValidator

from orderwitness.models.base import StrictModel
from orderwitness.models.incident import looks_like_credential

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
SHAM_PLACEBO_NAME = "OW_SHAM_PLACEBO"


def _check_name(name: str) -> str:
    if not _NAME.fullmatch(name):
        raise ValueError(f"handle name must be an identifier: {name!r}")
    if looks_like_credential(name):
        raise ValueError(f"handle name looks like a credential: {name!r}")
    return name


class StateHandle(StrictModel):
    """One piece of shared state, written ``env:NAME`` for an environment key.

    Captured values can be sensitive, so names that look like credentials are
    rejected. Values themselves never appear in a handle or a report.
    """

    kind: Literal["env"]
    name: Annotated[str, AfterValidator(_check_name)]

    @classmethod
    def parse(cls, text: str) -> Self:
        """Parse a user-supplied ``env:NAME``. The sham's placebo key is not a valid target."""
        kind, sep, name = text.partition(":")
        if not sep or kind != "env":
            raise ValueError(f"handle must look like env:NAME, got {text!r}")
        if name == SHAM_PLACEBO_NAME:
            raise ValueError(f"{SHAM_PLACEBO_NAME} is reserved for the sham arm")
        return cls(kind="env", name=name)

    def __str__(self) -> str:
        return f"{self.kind}:{self.name}"


PLACEBO = StateHandle(kind="env", name=SHAM_PLACEBO_NAME)
"""The predeclared inert key the sham arm restores; nothing in a project should touch it."""
