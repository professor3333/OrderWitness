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


@dataclass(frozen=True)
class HandleState:
    """A captured state. The value lives in memory only and never enters a report."""

    present: bool
    value: str | None = field(default=None, repr=False)

    @classmethod
    def read(cls, path: Path) -> Self | None:
        """The state the recorder captured, or None if the donor never got that far."""
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        present, value = data.get("present"), data.get("value")
        if not isinstance(present, bool) or not (value is None or isinstance(value, str)):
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
