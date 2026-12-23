"""State interventions passed to a replay, and states captured from a donor run."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Self

from pydantic import TypeAdapter

from orderwitness.models.handle import StateHandle
from orderwitness.models.incident import NodeId

_NODE_ID = TypeAdapter[str](NodeId)
Mode = Literal["restore", "transfer", "capture"]
MAX_STATE_BYTES = 256 * 1024
"""A captured state file larger than this is refused unread; the guest caps values at 64 KiB."""
_MAX_DEPTH = 32


def is_json_data(value: object, depth: int = 0) -> bool:
    """Plain JSON data of exact builtin types, as ADR 0011 allows a captured value to be."""
    if depth > _MAX_DEPTH:
        return False
    if value is None or type(value) in (bool, int, str):
        return True
    if type(value) is float:
        return value == value and value not in (float("inf"), float("-inf"))
    if type(value) is list:
        return all(is_json_data(item, depth + 1) for item in value)
    if type(value) is dict:
        return all(
            type(key) is str and is_json_data(item, depth + 1) for key, item in value.items()
        )
    return False


@dataclass(frozen=True)
class HandleState:
    """A captured state. The value lives in memory only and never enters a report.

    For an environment variable the value is a string; for an attribute handle it is plain
    JSON data. The guest writes it, so it is checked again here before it is used.
    """

    present: bool
    value: object = field(default=None, repr=False)

    @classmethod
    def read(cls, path: Path) -> Self | None:
        """The state the recorder captured, or None if the donor never got that far.

        An empty file counts as missing: the runner creates it before the guest starts.
        """
        if not path.exists() or path.stat().st_size == 0:
            return None
        if path.stat().st_size > MAX_STATE_BYTES:
            raise ValueError("captured state file is too large")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("captured state file is malformed")
        present, value = data.get("present"), data.get("value")
        if not isinstance(present, bool) or not is_json_data(value):
            raise ValueError("captured state file is malformed")
        return cls(present=present, value=value if present else None)

    def write(self, path: Path) -> None:
        path.write_text(
            json.dumps({"present": self.present, "value": self.value}), encoding="utf-8"
        )


@dataclass(frozen=True)
class Intervention:
    """One state change the recorder makes at ``node``: before setup, or after teardown."""

    mode: Mode
    handle: StateHandle
    node: str
    state: HandleState | None = None

    def __post_init__(self) -> None:
        _NODE_ID.validate_python(self.node)
        if (self.mode == "transfer") != (self.state is not None):
            raise ValueError("a transfer needs a captured state, and only a transfer takes one")

    def spec(self, state_path: str | None) -> dict[str, str]:
        """The recorder's JSON spec. ``state_path`` is where the guest reads or writes the state."""
        spec = {
            "mode": self.mode,
            "kind": self.handle.kind,
            "name": self.handle.name,
            "node": self.node,
        }
        if self.mode != "restore":
            if state_path is None:
                raise ValueError(f"a {self.mode} needs a state path")
            spec["state_path"] = state_path
        return spec
