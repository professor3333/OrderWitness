"""Receipts kept beside the ledger, one file per attempt, on disk before the ledger hears of them.

A receipt is written and flushed, together with its directory entry, before its attempt is
committed. A worker that dies in between leaves the receipt behind, and resumption commits
it at its actual cost instead of charging the attempt in full.
"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import ValidationError

from orderwitness.ledger.errors import LedgerError
from orderwitness.ledger.records import digest
from orderwitness.models.base import StrictModel


class ReceiptStoreError(LedgerError):
    """A stored receipt is missing, unreadable, or not the one the ledger committed."""

    code = "MISSING_EVIDENCE"


class RecordEndedError(ReceiptStoreError):
    """A replay asked for a step its run's record does not hold, and it may spend nothing."""


class DurableStore[T: StrictModel]:
    """One file per attempt, named by the digest of its dispatch key, written durably.

    Receipts hold guest output and model replies, so the directory stays local: it is never
    published.
    """

    def __init__(self, directory: Path, model: type[T]) -> None:
        self.directory = directory
        self.model = model
        directory.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        return self.directory / f"{digest(key)}.json"

    def put(self, key: str, receipt: T) -> str:
        """Write the receipt and flush it to disk before returning its digest."""
        text = receipt.model_dump_json()
        write_durably(self.path(key), text)
        return digest(text)

    def get(self, key: str) -> tuple[str, T] | None:
        """The stored receipt and its digest, or None if this attempt left none."""
        try:
            text = self.path(key).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        try:
            receipt = self.model.model_validate_json(text)
        except ValidationError as error:
            raise ReceiptStoreError(f"the receipt stored for {key} does not parse") from error
        return digest(text), receipt


def write_durably(target: Path, text: str) -> None:
    """Write ``text`` whole under ``target``, flushed to disk with its directory entry."""
    temporary = target.with_name(target.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(target)
    directory = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
