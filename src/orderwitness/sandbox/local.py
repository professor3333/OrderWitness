"""Run an exact node order in a fresh pytest process on the local machine.

This runner provides process freshness and a scrubbed environment. It is
**not a sandbox**: the test code runs with the caller's user, filesystem and
network. Use it only for trusted fixture projects and development. Third-party
repositories must go through an isolated runner.
"""

from __future__ import annotations

import contextlib
import os
import selectors
import shutil
import signal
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
KILL_GRACE_S = 5.0
MAX_OUTPUT_BYTES = 8 * 1024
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
            exit_code, output, timed_out = _execute(argv, project, env, self.timeout_s)
            wall_ms = int((time.monotonic() - started) * 1000)
            events, stream_error = _read_events(events_path)

        return RunReceipt(
            requested=requested,
            events=events,
            exit_code=exit_code,
            timed_out=timed_out,
            wall_ms=wall_ms,
            output_tail=output.tail.decode("utf-8", "replace"),
            output_truncated=output.truncated,
            stream_error=stream_error,
        )

    def _argv(
        self, project: Path, events_path: Path, order_path: Path, requested: tuple[str, ...]
    ) -> list[str]:
        # Anchor a relative interpreter path to the caller, not to the project the child
        # starts in. abspath, not realpath: a venv's python is a symlink, and following it
        # would launch the base interpreter without the venv's packages.
        python = os.path.abspath(self.python)
        argv = [python, "-m", "pytest", "-p", PLUGIN_MODULE, "-p", "no:cacheprovider"]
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


class _TailBuffer:
    """Keeps only the last ``limit`` bytes of a stream, plus how much was seen."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._data = bytearray()
        self._seen = 0

    def feed(self, chunk: bytes) -> None:
        self._seen += len(chunk)
        self._data += chunk
        if len(self._data) > self._limit:
            del self._data[: -self._limit]

    @property
    def tail(self) -> bytes:
        return bytes(self._data)

    @property
    def truncated(self) -> bool:
        return self._seen > self._limit


def _drain(fd: int, buffer: _TailBuffer, deadline: float) -> bool:
    """Read ``fd`` into ``buffer`` until EOF (returns True) or ``deadline`` (False)."""
    with selectors.DefaultSelector() as selector:
        selector.register(fd, selectors.EVENT_READ)
        while (remaining := deadline - time.monotonic()) > 0:
            if selector.select(remaining):
                chunk = os.read(fd, 65536)
                if not chunk:
                    return True
                buffer.feed(chunk)
    return False


def _execute(
    argv: list[str], cwd: Path, env: dict[str, str], timeout_s: float
) -> tuple[int | None, _TailBuffer, bool]:
    """Run ``argv`` as the leader of a new process group and always reap the whole group.

    Output is streamed through a bounded tail buffer, so a test that floods
    its output cannot exhaust the controller's memory. On timeout every
    process in the group is killed. After a normal exit the group is swept as
    well, so background processes started by tests cannot outlive the run and
    leak state into the next one.
    """
    output = _TailBuffer(MAX_OUTPUT_BYTES)
    deadline = time.monotonic() + timeout_s
    with subprocess.Popen(  # noqa: S603 - argv is built from validated parts
        argv,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    ) as process:
        if process.stdout is None:  # pragma: no cover - guaranteed by stdout=PIPE
            raise RuntimeError("stdout pipe was not created")
        fd = process.stdout.fileno()
        try:
            if _drain(fd, output, deadline):
                try:
                    process.wait(timeout=max(deadline - time.monotonic(), 0.0))
                    return process.returncode, output, False
                except subprocess.TimeoutExpired:
                    pass
            _kill_group(process.pid)
            # Collect what the killed group already wrote. If a process escaped the
            # group and still holds the pipe, stop reading after the grace period.
            _drain(fd, output, time.monotonic() + KILL_GRACE_S)
            return None, output, True
        finally:
            _kill_group(process.pid)


def _kill_group(pgid: int) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pgid, signal.SIGKILL)


def _read_events(path: Path) -> tuple[tuple[RecorderEvent, ...], str | None]:
    if not path.exists():
        return (), "recorder produced no event stream"
    try:
        return parse_events(path.read_bytes()), None
    except EventStreamError as error:
        return (), str(error)
