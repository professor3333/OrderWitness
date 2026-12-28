"""Run a throwaway pytest project in a fresh process with the recorder loaded."""

from __future__ import annotations

import json
import os
import subprocess
import textwrap
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from orderwitness.recorder import GUEST_PLUGIN_DIR, PLUGIN_MODULE
from tests.conftest import GuestInterpreter


@dataclass(frozen=True)
class RecordedRun:
    returncode: int
    events: list[dict[str, Any]]
    output: str
    raw: bytes

    def of_type(self, event: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e["event"] == event]


RunRecorded = Callable[..., RecordedRun]


@pytest.fixture
def run_recorded(tmp_path: Path, guest: GuestInterpreter) -> RunRecorded:
    """Write ``files`` into an isolated project and run pytest on it with the recorder."""

    def run(
        files: dict[str, str],
        *args: str,
        record: bool = True,
        recorder: str = str(GUEST_PLUGIN_DIR),
        starting_path: Sequence[str] = (),
    ) -> RecordedRun:
        project = tmp_path / "project"
        project.mkdir(exist_ok=True)
        (project / "pytest.ini").write_text("[pytest]\n")
        for name, source in files.items():
            path = project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(source))
        events_path = tmp_path / "events.jsonl"
        command = [
            str(guest.python),
            "-m",
            "pytest",
            "-p",
            PLUGIN_MODULE,
            "-p",
            "no:cacheprovider",
            f"--rootdir={project}",
        ]
        if record:
            command.append(f"--ow-events={events_path}")
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
        env |= {
            "PYTHONPATH": os.pathsep.join([recorder, *starting_path]),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        result = subprocess.run(
            [*command, *args],
            cwd=project,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        raw = events_path.read_bytes() if events_path.exists() else b""
        events = [json.loads(line) for line in raw.decode().splitlines()]
        return RecordedRun(result.returncode, events, result.stdout + result.stderr, raw)

    return run
