"""Bounded, process-group-safe execution of one child command."""

from __future__ import annotations

import contextlib
import os
import selectors
import signal
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

KILL_GRACE_S = 5.0
MAX_OUTPUT_BYTES = 8 * 1024


@dataclass(frozen=True)
class Execution:
    """How one child command ended and the tail of what it printed."""

    exit_code: int | None
    timed_out: bool
    wall_ms: int
    output_tail: str
    output_truncated: bool


class TailBuffer:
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


def execute(
    argv: list[str],
    *,
    cwd: Path,
    env: Mapping[str, str],
    timeout_s: float,
    on_timeout: Callable[[], None] | None = None,
) -> Execution:
    """Run ``argv`` as the leader of a new process group and always reap the whole group.

    Output is streamed through a bounded tail buffer, so a child that floods
    its output cannot exhaust the controller's memory. On timeout,
    ``on_timeout`` runs first (for resources the group does not own, such as a
    container), then every process in the group is killed. After a normal exit
    the group is swept as well, so background processes cannot outlive the run.
    """
    output = TailBuffer(MAX_OUTPUT_BYTES)
    started = time.monotonic()
    deadline = started + timeout_s
    exit_code: int | None = None
    timed_out = False
    with subprocess.Popen(  # noqa: S603 - callers build argv from validated parts
        argv,
        cwd=cwd,
        env=dict(env),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    ) as process:
        if process.stdout is None:  # pragma: no cover - guaranteed by stdout=PIPE
            raise RuntimeError("stdout pipe was not created")
        fd = process.stdout.fileno()
        try:
            finished = False
            if _drain(fd, output, deadline):
                try:
                    process.wait(timeout=max(deadline - time.monotonic(), 0.0))
                    exit_code, finished = process.returncode, True
                except subprocess.TimeoutExpired:
                    pass
            if not finished:
                timed_out = True
                try:
                    if on_timeout is not None:
                        on_timeout()
                finally:
                    kill_group(process.pid)
                # Collect what the killed group already wrote. If a process escaped the
                # group and still holds the pipe, stop reading after the grace period.
                _drain(fd, output, time.monotonic() + KILL_GRACE_S)
        finally:
            kill_group(process.pid)
    return Execution(
        exit_code=exit_code,
        timed_out=timed_out,
        wall_ms=int((time.monotonic() - started) * 1000),
        output_tail=output.tail.decode("utf-8", "replace"),
        output_truncated=output.truncated,
    )


def kill_group(pgid: int) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pgid, signal.SIGKILL)


def _drain(fd: int, buffer: TailBuffer, deadline: float) -> bool:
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
