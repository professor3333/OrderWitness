"""Guest output past its retention, aged by the ledger's own record of when each replay settled.

A receipt keeps what the guest printed in a file beside it (ADR 0044). Nothing reads that
output once the replay is over, so it can go after a while without changing anything the
ledger committed. Its age is taken from the ledger, not from the file: copying a file resets
its times. An output whose replay has not settled is left alone, and one no attempt in this
ledger names is aged by its file's modification time.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from orderwitness.ledger.metered import OUTPUT_SUFFIX, ReceiptStore
from orderwitness.ledger.records import AttemptKind, AttemptState, digest
from orderwitness.ledger.store import Ledger

DAY_MS = 86_400_000
DEFAULT_DAYS = 7
OUTPUT_NAME = re.compile(rf"[0-9a-f]{{64}}{re.escape(OUTPUT_SUFFIX)}")


@dataclass(frozen=True)
class KeptOutput:
    path: Path
    size: int
    since_ms: int
    """When its replay settled, or, for an output no attempt names, when the file was written."""
    named: bool
    """Whether an attempt in the ledger names it."""


@dataclass(frozen=True)
class Retention:
    expired: tuple[KeptOutput, ...]
    """Outputs at least the retention old: these may go."""
    younger: int
    unsettled: int
    """Outputs of replays still going, which are left alone whatever their age."""
    inside: int
    """Receipts at least the retention old, written before outputs were kept apart, that still
    hold their output inside: removing it would break the digest the ledger committed."""


def retention(ledger: Ledger, store: ReceiptStore, *, now_ms: int, days: int) -> Retention:
    """Sort the store's outputs by age, and count old receipts that keep their output inside."""
    if days < 0:
        raise ValueError("a retention cannot be negative")
    cutoff = now_ms - days * DAY_MS
    attempts = {
        digest(attempt.key): attempt
        for run in ledger.runs()
        for attempt in ledger.attempts(run.run_id)
        if attempt.kind is AttemptKind.PROBE
    }
    expired: list[KeptOutput] = []
    younger = unsettled = 0
    for path in sorted(store.directory.iterdir()) if store.directory.is_dir() else ():
        if not OUTPUT_NAME.fullmatch(path.name) or path.is_symlink() or not path.is_file():
            continue
        status = path.stat()
        attempt = attempts.get(path.name.removesuffix(OUTPUT_SUFFIX))
        if attempt is None:
            since = status.st_mtime_ns // 1_000_000
        elif attempt.settled_ms is None:
            unsettled += 1
            continue
        else:
            since = attempt.settled_ms
        if since > cutoff:
            younger += 1
            continue
        expired.append(KeptOutput(path, status.st_size, since, named=attempt is not None))
    inside = 0
    for attempt in attempts.values():
        if attempt.state is not AttemptState.COMMITTED or (attempt.settled_ms or 0) > cutoff:
            continue
        stored = store.get(attempt.key)
        if stored is not None and stored[1].output_tail:
            inside += 1
    return Retention(tuple(expired), younger, unsettled, inside)


def purge(outputs: tuple[KeptOutput, ...]) -> tuple[KeptOutput, ...]:
    """Remove the outputs; return those that could not be removed."""
    failed: list[KeptOutput] = []
    for output in outputs:
        try:
            output.path.unlink(missing_ok=True)
        except OSError:
            failed.append(output)
    return tuple(failed)
