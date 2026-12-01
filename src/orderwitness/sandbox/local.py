"""Run an exact node order in a fresh pytest process on the local machine.

This runner provides process freshness and a scrubbed environment. It is
**not a sandbox**: the test code runs with the caller's user, filesystem and
network. Use it only for trusted fixture projects and development. Third-party
repositories must go through an isolated runner.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter

from orderwitness.models.incident import NodeId
from orderwitness.recorder import GUEST_PLUGIN_DIR, PLUGIN_MODULE
from orderwitness.recorder.events import EventStreamError, RecorderEvent, parse_events
from orderwitness.sandbox.receipt import RunReceipt

DEFAULT_TIMEOUT_S = 15.0
SAFE_PATH = "/usr/local/bin:/usr/bin:/bin"

_NODE_ID = TypeAdapter[str](NodeId)


@dataclass(frozen=True)
class LocalRunner:
    """Fresh-process runner for trusted projects. See the module docstring."""

    python: Path
    timeout_s: float = DEFAULT_TIMEOUT_S
    hash_seed: str = "0"
    disabled_plugins: tuple[str, ...] = ()

    def run(self, project: Path, order: Sequence[str]) -> RunReceipt:
        requested = tuple(_NODE_ID.validate_python(nodeid) for nodeid in order)
        if not requested:
            raise ValueError("order must contain at least one node ID")
        project = project.resolve(strict=True)

        with tempfile.TemporaryDirectory(prefix="ow-run-") as scratch_name:
            scratch = Path(scratch_name)
            plugin_dir = scratch / "plugin"
            plugin_dir.mkdir()
            shutil.copy2(GUEST_PLUGIN_DIR / f"{PLUGIN_MODULE}.py", plugin_dir)
            home = scratch / "home"
            home.mkdir()
            events_path = scratch / "events.jsonl"
            order_path = scratch / "order.txt"
            order_path.write_text("".join(f"{nodeid}\n" for nodeid in requested), encoding="utf-8")

            argv = self._argv(project, events_path, order_path, requested)
            env = self._env(plugin_dir, home)
            started = time.monotonic()
            try:
                completed = subprocess.run(  # noqa: S603 - argv is built from validated parts
                    argv,
                    cwd=project,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=self.timeout_s,
                    check=False,
                )
                exit_code: int | None = completed.returncode
                output, timed_out = completed.stdout, False
            except subprocess.TimeoutExpired as expired:
                exit_code, timed_out = None, True
                output = expired.output or b""
            wall_ms = int((time.monotonic() - started) * 1000)
            events, stream_error = _read_events(events_path)

        return RunReceipt(
            requested=requested,
            events=events,
            exit_code=exit_code,
            timed_out=timed_out,
            wall_ms=wall_ms,
            output_tail=output.decode("utf-8", "replace"),
            output_truncated=False,
            stream_error=stream_error,
        )

    def _argv(
        self, project: Path, events_path: Path, order_path: Path, requested: tuple[str, ...]
    ) -> list[str]:
        argv = [str(self.python), "-m", "pytest", "-p", PLUGIN_MODULE, "-p", "no:cacheprovider"]
        for name in self.disabled_plugins:
            argv += ["-p", f"no:{name}"]
        argv += [
            f"--rootdir={project}",
            f"--ow-events={events_path}",
            f"--ow-order={order_path}",
            "-q",
        ]
        # Collect only the files that hold requested nodes; the order file decides the rest.
        argv += list(dict.fromkeys(nodeid.split("::", 1)[0] for nodeid in requested))
        return argv

    def _env(self, plugin_dir: Path, home: Path) -> dict[str, str]:
        """A fixed environment: nothing is inherited from the host process."""
        return {
            "PATH": SAFE_PATH,
            "HOME": str(home),
            "LC_ALL": "C",
            "PYTHONHASHSEED": self.hash_seed,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": str(plugin_dir),
        }


def _read_events(path: Path) -> tuple[tuple[RecorderEvent, ...], str | None]:
    if not path.exists():
        return (), "recorder produced no event stream"
    try:
        return parse_events(path.read_bytes()), None
    except EventStreamError as error:
        return (), str(error)
