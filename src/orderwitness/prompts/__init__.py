"""The agent's prompts, versioned: each one is a text file whose digest a job's policy records.

A prompt is changed by adding a new version beside the old one, never by editing a version a
recorded run used, so a published run can always be matched to the exact words it was given.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from importlib import resources

SYSTEM = "system/v3"
TASK = "task/v2"
"""A model that chooses which state handle to restore, once the polluter is known."""
READING_SYSTEM = "system/v4"
READING_TASK = "task/v3"
"""The same, with the code index's locate and read and the newest read's lines (ADR 0030)."""
LOOP_SYSTEM = "system/loop1"
LOOP_TASK = "task/loop1"
"""A model that chooses every replay after the references (ADR 0025)."""
ANSWER_SYSTEM = "system/answer1"
ANSWER_TASK = "task/answer1"
"""A model that answers once, with no replay of its own (ADR 0025)."""


@dataclass(frozen=True)
class Prompt:
    name: str
    text: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()


def load(name: str) -> Prompt:
    """The prompt ``kind/version``, read from this package."""
    kind, _, version = name.partition("/")
    if not kind.isidentifier() or not version.isalnum():
        raise ValueError(f"a prompt is named kind/version, got {name!r}")
    path = resources.files(__package__).joinpath(kind, f"{version}.txt")
    return Prompt(name=name, text=path.read_text(encoding="utf-8"))
