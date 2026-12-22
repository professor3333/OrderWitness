"""The delivery worker's parts: one worker per ledger, what waits for a job, stopping (ADR 0040).

The steps themselves are the commands' code, so a pass does exactly what ``ow fetch``,
``ow snapshot`` and ``ow investigate --delivery`` would do one after another.
"""

from __future__ import annotations

import fcntl
import os
import signal
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import FrameType
from typing import Any

from orderwitness.ledger.records import Delivery, IntakeCode
from orderwitness.ledger.store import Ledger

MIN_EVERY_S = 10
"""The shortest wait between passes, so a worker never calls GitHub's API in a tight loop."""


class WorkerBusyError(Exception):
    """Another worker already holds the ledger."""


def lock_path(ledger: Path) -> Path:
    """The file a worker locks for as long as it runs: ``LEDGER.worker.lock``."""
    return Path(f"{ledger}.worker.lock")


@contextmanager
def exclusive(ledger: Path) -> Iterator[None]:
    """Hold the ledger's worker lock, or refuse at once if another worker holds it.

    The lock is the kernel's, on an open file, so it ends with the process however the
    process ends; the file itself stays and is reused.
    """
    path = lock_path(ledger)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise WorkerBusyError(f"another worker holds the ledger ({path} is locked)") from error
        yield
    finally:
        os.close(descriptor)


def waiting_for_a_job(ledger: Ledger) -> tuple[Delivery, ...]:
    """Recorded deliveries whose incident was fetched, in the order they arrived."""
    fetched = {
        (f.installation, f.delivery_id) for f in ledger.fetches() if f.incident_digest is not None
    }
    return tuple(
        d
        for d in ledger.deliveries()
        if d.code is IntakeCode.RECORDED and (d.installation, d.delivery_id) in fetched
    )


class Stop:
    """Set by ``SIGTERM`` or a first ``Ctrl-C``; a second ``Ctrl-C`` interrupts at once."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._previous: dict[signal.Signals, Any] = {}

    def __bool__(self) -> bool:
        return self._event.is_set()

    def wait(self, seconds: float) -> bool:
        """Sleep up to ``seconds``; true if the worker was asked to stop meanwhile."""
        return self._event.wait(seconds)

    def set(self) -> None:
        self._event.set()

    @contextmanager
    def installed(self) -> Iterator[Stop]:
        """Catch ``SIGTERM`` and ``SIGINT`` while the worker runs, then restore the old handlers."""
        for caught in (signal.SIGTERM, signal.SIGINT):
            self._previous[caught] = signal.signal(caught, self._caught)
        try:
            yield self
        finally:
            for restored, handler in self._previous.items():
                signal.signal(restored, handler)

    def _caught(self, number: int, frame: FrameType | None) -> None:
        self._event.set()
        if number == signal.SIGINT:
            signal.signal(signal.SIGINT, signal.default_int_handler)
