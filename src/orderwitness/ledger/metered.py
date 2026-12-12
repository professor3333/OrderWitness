"""Replays paid for through the ledger, with their receipts kept on disk.

Every probe is reserved at its worst case, dispatched, run, written to disk, and
only then committed with the receipt's digest. A worker that dies after running a
probe leaves a receipt behind, so the next worker commits it instead of charging
it in full.

Search is deterministic given its probes' outcomes, so a search run again after an
interruption asks for the same probes in the same order. Each one already
committed is answered from its stored receipt, labelled as reused, and costs
nothing new. Reuse serves exploration only: a stored receipt is never counted as
an independent repetition, and the witness and verifier always run fresh trials.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from orderwitness.ledger.budget import Charge
from orderwitness.ledger.errors import AttemptError, LedgerError
from orderwitness.ledger.records import (
    OPEN_ATTEMPT_STATES,
    Attempt,
    AttemptKind,
    AttemptState,
    Lease,
    canonical_json,
    digest,
)
from orderwitness.ledger.resume import FoundReceipt
from orderwitness.ledger.store import Ledger
from orderwitness.probe.witness import Runner
from orderwitness.sandbox.receipt import RunReceipt


class ReceiptStoreError(LedgerError):
    """A stored receipt is missing, unreadable, or not the one the ledger committed."""

    code = "MISSING_EVIDENCE"


class ReceiptStore:
    """One file per attempt, named by the digest of its dispatch key, written durably.

    Receipts hold guest output, so the directory stays local: it is never published.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        return self.directory / f"{digest(key)}.json"

    def put(self, key: str, receipt: RunReceipt) -> str:
        """Write the receipt and flush it to disk before returning its digest."""
        text = receipt.model_dump_json()
        target = self.path(key)
        temporary = target.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(target)
        directory = os.open(self.directory, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        return digest(text)

    def get(self, key: str) -> tuple[str, RunReceipt] | None:
        """The stored receipt and its digest, or None if this attempt left none."""
        try:
            text = self.path(key).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        try:
            receipt = RunReceipt.model_validate_json(text)
        except ValueError as error:
            raise ReceiptStoreError(f"the receipt stored for {key} does not parse") from error
        return digest(text), receipt

    def find(self, attempt: Attempt) -> FoundReceipt | None:
        """Resumption's lookup: a probe that ran cost exactly its reservation."""
        stored = self.get(attempt.key)
        if stored is None or attempt.kind is not AttemptKind.PROBE:
            return None
        return FoundReceipt(digest=stored[0], actual=Charge.probe())


def probe_key(run_id: str, index: int, order: Sequence[str], attempt: int = 1) -> str:
    """The dispatch key of the ``index``-th probe of a run's search, and of its retries."""
    base = f"{run_id}/probe/{index}/{digest(canonical_json(list(order)))[:16]}"
    return base if attempt == 1 else f"{base}#{attempt}"


class MeteredRunner:
    """A runner whose every replay is reserved, dispatched and committed in the ledger.

    Without a lease, nothing is reserved: every probe must be answered from a receipt an
    earlier run committed. That is how the report of a closed run is rebuilt.
    """

    def __init__(
        self,
        inner: Runner,
        ledger: Ledger,
        receipts: ReceiptStore,
        *,
        run_id: str,
        lease: Lease | None,
        ttl_ms: int,
    ) -> None:
        if lease is not None and lease.run_id != run_id:
            raise ValueError("the lease is for another run")
        self.inner = inner
        self.ledger = ledger
        self.receipts = receipts
        self.run_id = run_id
        self.lease = lease
        self.ttl_ms = ttl_ms
        self.reused: list[int] = []
        """Indices of the probes answered from a stored receipt."""
        self.paid: list[str] = []
        """Dispatch keys of the probes this runner reserved and ran."""
        self._index = 0

    def run(self, project: Path, order: Sequence[str]) -> RunReceipt:
        index = self._index
        self._index += 1
        attempt = 1
        while True:
            key = probe_key(self.run_id, index, order, attempt)
            try:
                existing = self.ledger.attempt(key)
            except AttemptError:
                break
            if existing.state is AttemptState.COMMITTED:
                return self._stored(index, key, existing)
            if existing.state in OPEN_ATTEMPT_STATES:
                raise LedgerError(f"attempt {key} is still {existing.state}; resume the run first")
            attempt += 1
        if self.lease is None:
            raise ReceiptStoreError(f"probe {index} was never committed, and nothing may be spent")
        self.lease = self.ledger.renew(self.lease, ttl_ms=self.ttl_ms)
        return self._paid(self.lease, project, order, key)

    def _stored(self, index: int, key: str, attempt: Attempt) -> RunReceipt:
        stored = self.receipts.get(key)
        if stored is None:
            raise ReceiptStoreError(f"the receipt committed for {key} is missing")
        found, receipt = stored
        if found != attempt.receipt_digest:
            raise ReceiptStoreError(f"the receipt stored for {key} is not the one committed")
        self.reused.append(index)
        return receipt

    def _paid(self, lease: Lease, project: Path, order: Sequence[str], key: str) -> RunReceipt:
        self.ledger.reserve(
            lease,
            key=key,
            kind=AttemptKind.PROBE,
            action_digest=digest(canonical_json(list(order))),
            worst=Charge.probe(),
        )
        self.ledger.dispatch(lease, key)
        try:
            receipt = self.inner.run(project, order)
        except BaseException:
            self.ledger.lose(lease, key)
            raise
        receipt_digest = self.receipts.put(key, receipt)
        self.ledger.commit(lease, key, actual=Charge.probe(), receipt_digest=receipt_digest)
        self.paid.append(key)
        return receipt
