"""Backing up a ledger, and restoring it without paying twice (ADR 0028).

A backup is a directory. The database is copied first, in one step, with SQLite's online
backup API, so the copy is consistent even while a worker writes. The stores beside the
ledger are copied next: every receipt is on disk before its attempt is committed, so the
snapshot's receipts are all there by then. The copy is checked, and a manifest is written
last. A restore never overwrites, checks every file against the manifest, and then stops
each run the backup held where it could still spend.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError

from orderwitness.ledger.cancel import CancelReport, cancel
from orderwitness.ledger.errors import LedgerError
from orderwitness.ledger.records import RESERVING_PHASES, AttemptKind, RunPhase, digest
from orderwitness.ledger.resume import ReceiptLookup
from orderwitness.ledger.schema import SCHEMA_VERSION
from orderwitness.ledger.store import Clock, Ledger, wall_clock_ms
from orderwitness.models.base import StrictModel

MANIFEST = "MANIFEST.json"
DATABASE = "ledger.db"
STORES = ("receipts", "decisions", "submissions", "streams", "incidents")
"""The stores beside a ledger; fetched streams and captured incidents came with schema 4."""
"""The stores a job or search keeps beside a ledger at ``PATH``, each as ``PATH.<store>``."""
STORED_BY_KIND = {AttemptKind.PROBE: "receipts", AttemptKind.DECISION: "decisions"}
"""The store holding the file a committed attempt names. A read keeps none: its answer comes
again from the pinned source tree."""
STILL_SPENDING = frozenset({RunPhase.QUEUED, *RESERVING_PHASES})
"""The phases from which a run can still reserve something."""
STORED_NAME = re.compile(r"[0-9a-f]{64}\.jsonl?")
FORMAT: Literal[1] = 1


class BackupError(LedgerError):
    """A backup could not be taken or restored, or a directory is not a whole, unchanged one."""

    code = "BACKUP"


class BackedUpFile(StrictModel):
    path: str = Field(min_length=1)
    """Relative to the backup directory, with ``/`` between parts."""
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size: int = Field(ge=0)


class BackupManifest(StrictModel):
    format: Literal[1] = FORMAT
    taken_ms: int
    """When the database was copied: the moment the backup stands for."""
    schema_version: int = Field(ge=1)
    runs: int = Field(ge=0)
    attempts: int = Field(ge=0)
    events: int = Field(ge=0)
    still_spending: tuple[str, ...]
    """The runs a restore stops, because they could still reserve something."""
    files: tuple[BackedUpFile, ...]


def backup(ledger: Path, to: Path, *, clock: Clock = wall_clock_ms) -> BackupManifest:
    """Copy the ledger at ``ledger`` and its stores into the new directory ``to``."""
    if not ledger.is_file():
        raise BackupError(f"no ledger at {ledger}")
    if to.exists() or to.is_symlink():
        raise BackupError(f"{to} already exists; a backup never overwrites")
    to.parent.mkdir(parents=True, exist_ok=True)
    partial = to.with_name(f".{to.name}.partial-{os.getpid()}")
    partial.mkdir()
    try:
        taken = clock()
        _copy_database(ledger, partial / DATABASE)
        for store in STORES:
            _copy_store(_store(ledger, store), partial / store)
        manifest = _checked(partial, taken)
        _write_durably(partial / MANIFEST, manifest.model_dump_json(indent=1) + "\n")
        _sync_directory(partial)
        partial.rename(to)
        _sync_directory(to.parent)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return manifest


def read_manifest(backup_dir: Path) -> BackupManifest:
    """The manifest of a whole backup; a directory without one is not a backup."""
    try:
        text = (backup_dir / MANIFEST).read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise BackupError(
            f"{backup_dir} holds no {MANIFEST}, so it is not a whole backup"
        ) from error
    try:
        return BackupManifest.model_validate_json(text)
    except ValidationError as error:
        raise BackupError(f"the {MANIFEST} in {backup_dir} does not parse") from error


def restore(backup_dir: Path, ledger: Path) -> BackupManifest:
    """Copy a checked backup to a new ledger at ``ledger``; nothing there may exist yet."""
    manifest = read_manifest(backup_dir)
    _unchanged(backup_dir, manifest)
    targets = [ledger, Path(f"{ledger}-wal"), Path(f"{ledger}-shm")]
    targets += [_store(ledger, store) for store in STORES]
    for target in targets:
        if target.exists() or target.is_symlink():
            raise BackupError(f"{target} already exists; a restore never overwrites")
    ledger.parent.mkdir(parents=True, exist_ok=True)
    made: list[Path] = []
    try:
        for store in STORES:
            if (backup_dir / store).is_dir():
                made.append(_store(ledger, store))
                _copy_store(backup_dir / store, made[-1])
        # The database goes last, under a temporary name: a restore cut short leaves no ledger.
        staged = ledger.with_name(f".{ledger.name}.restoring-{os.getpid()}")
        made.append(staged)
        _copy_durably(backup_dir / DATABASE, staged)
        staged.rename(ledger)
        made[-1] = ledger
        _sync_directory(ledger.parent)
        with Ledger.open(ledger):
            pass  # opening upgrades an older schema, as any ledger is upgraded
        _integrity(ledger)
    except BaseException:
        for path in made:
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
        raise
    return manifest


def stop_unfinished(
    ledger: Ledger, manifest: BackupManifest, *, find_receipt: ReceiptLookup, ttl_ms: int
) -> tuple[CancelReport, ...]:
    """Ask every run that could still spend to stop, and close those no live lease holds.

    The original may have gone on after the backup. Its later steps are unknown here, so the
    restored ledger must never let a run pay for them again (invariant 3).
    """
    when = datetime.fromtimestamp(manifest.taken_ms / 1000, UTC).isoformat(timespec="seconds")
    reason = f"restored from a backup taken at {when}; what this run did after it is unknown"
    spending = sorted(run.run_id for run in ledger.runs() if run.phase in STILL_SPENDING)
    return tuple(
        cancel(ledger, run_id, reason=reason, find_receipt=find_receipt, ttl_ms=ttl_ms)
        for run_id in spending
    )


def _store(ledger: Path, store: str) -> Path:
    return Path(f"{ledger}.{store}")


def _copy_database(ledger: Path, target: Path) -> None:
    """One step of the online backup API, over a connection that may not change the original."""
    try:
        with closing(_read_only(ledger)) as source, closing(sqlite3.connect(target)) as copy:
            source.backup(copy)
            # A single file, with no write-ahead log beside it; a restore opens it in WAL mode.
            copy.execute("PRAGMA journal_mode = DELETE")
    except sqlite3.Error as error:
        raise BackupError(f"{ledger} cannot be copied as a ledger: {error}") from error
    _sync_file(target)


def _copy_store(source: Path, target: Path) -> None:
    """Copy the stored files; files still being written, and anything else, are not receipts."""
    if not source.is_dir():
        return
    target.mkdir()
    for entry in sorted(source.iterdir()):
        if not STORED_NAME.fullmatch(entry.name):
            continue
        if entry.is_symlink() or not entry.is_file():
            raise BackupError(f"{source.name}/{entry.name} is not a regular file")
        _copy_durably(entry, target / entry.name)
    _sync_directory(target)


def _checked(root: Path, taken: int) -> BackupManifest:
    """Check the copy, and describe it, before anyone may call it a backup."""
    _integrity(root / DATABASE)
    with closing(_read_only(root / DATABASE)) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if not 1 <= version <= SCHEMA_VERSION:
            raise BackupError(
                f"the ledger has schema {version}; this build backs up 1 to {SCHEMA_VERSION}"
            )
        committed = db.execute(
            "SELECT key, kind, receipt_digest FROM attempts WHERE state = 'committed'"
        )
        for key, kind, receipt in committed:
            store = STORED_BY_KIND.get(AttemptKind(kind))
            if store is not None:
                _holds(root / store / f"{digest(key)}.json", receipt, what=f"{kind} {key}")
        froze = db.execute(
            "SELECT DISTINCT run_id FROM events WHERE kind = 'phase_changed'"
            " AND json_extract(payload, '$.to') = ?",
            (RunPhase.VERIFYING.value,),
        )
        for (run_id,) in froze:
            if not (root / "submissions" / f"{digest(run_id)}.json").is_file():
                raise BackupError(f"run {run_id} froze a claim, and the claim is not stored")
        fetched = (
            db.execute("SELECT delivery_id, stream_sha256, incident_digest FROM fetches")
            if version >= 4
            else ()
        )
        for delivery_id, stream, incident in fetched:
            what = f"the fetch of delivery {delivery_id}"
            if stream is not None:
                _holds_bytes(root / "streams" / f"{stream}.jsonl", stream, what=f"{what}'s stream")
            if incident is not None:
                _holds(root / "incidents" / f"{incident}.json", incident, what=f"{what}'s incident")
        spending = tuple(
            run_id
            for (run_id, phase) in db.execute("SELECT id, phase FROM runs ORDER BY id")
            if RunPhase(phase) in STILL_SPENDING
        )
        counts = {
            table: db.execute(query).fetchone()[0]
            for table, query in (
                ("runs", "SELECT count(*) FROM runs"),
                ("attempts", "SELECT count(*) FROM attempts"),
                ("events", "SELECT count(*) FROM events"),
            )
        }
    return BackupManifest(
        taken_ms=taken,
        schema_version=version,
        runs=counts["runs"],
        attempts=counts["attempts"],
        events=counts["events"],
        still_spending=spending,
        files=tuple(_describe(root)),
    )


def _holds_bytes(path: Path, committed: str, *, what: str) -> None:
    """Like ``_holds``, for a file that need not be text, such as a fetched stream."""
    try:
        content = path.read_bytes()
    except FileNotFoundError as error:
        raise BackupError(f"the ledger recorded {what}, and its file is not stored") from error
    if hashlib.sha256(content).hexdigest() != committed:
        raise BackupError(f"the file stored for {what} is not the one the ledger recorded")


def _holds(path: Path, committed: str, *, what: str) -> None:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise BackupError(f"the ledger committed {what}, and its file is not stored") from error
    if digest(text) != committed:
        raise BackupError(f"the file stored for {what} is not the one the ledger committed")


def _unchanged(root: Path, manifest: BackupManifest) -> None:
    """Every file the manifest lists, as it lists it, and no other."""
    expected = {entry.path: entry for entry in manifest.files}
    found = {entry.path: entry for entry in _describe(root)}
    missing = sorted(expected.keys() - found.keys())
    extra = sorted(found.keys() - expected.keys())
    changed = sorted(p for p in expected.keys() & found.keys() if expected[p] != found[p])
    for problem, paths in (
        ("is missing", missing),
        ("is not in the manifest", extra),
        ("has changed since the backup", changed),
    ):
        if paths:
            more = f" (and {len(paths) - 1} more)" if len(paths) > 1 else ""
            raise BackupError(f"{root}: {paths[0]} {problem}{more}")
    if DATABASE not in found:
        raise BackupError(f"{root} holds no {DATABASE}")


def _describe(root: Path) -> Iterator[BackedUpFile]:
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise BackupError(f"{path.relative_to(root).as_posix()} is a link, not a file")
        if not path.is_file() or path == root / MANIFEST:
            continue
        data = path.read_bytes()
        yield BackedUpFile(
            path=path.relative_to(root).as_posix(),
            sha256=hashlib.sha256(data).hexdigest(),
            size=len(data),
        )


def _integrity(database: Path) -> None:
    try:
        with closing(_read_only(database)) as db:
            answer = [row[0] for row in db.execute("PRAGMA integrity_check")]
    except sqlite3.Error as error:
        raise BackupError(f"{database.name} cannot be read as a ledger: {error}") from error
    if answer != ["ok"]:
        raise BackupError(f"{database.name} fails SQLite's integrity check: {answer[0]}")


def _read_only(database: Path) -> sqlite3.Connection:
    """A connection that may not change the database, and that cleans up as any other does.

    A ``mode=ro`` connection would leave a write-ahead log and its index beside a WAL ledger.
    """
    db = sqlite3.connect(f"{database.resolve().as_uri()}?mode=rw", uri=True)
    db.execute("PRAGMA query_only = ON")
    return db


def _copy_durably(source: Path, target: Path) -> None:
    shutil.copyfile(source, target)
    _sync_file(target)


def _write_durably(target: Path, text: str) -> None:
    target.write_text(text, encoding="utf-8")
    _sync_file(target)


def _sync_file(path: Path) -> None:
    handle = os.open(path, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def _sync_directory(path: Path) -> None:
    _sync_file(path)
