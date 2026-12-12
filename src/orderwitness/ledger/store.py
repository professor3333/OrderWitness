"""The job ledger: one SQLite database, written only inside immediate transactions.

Every change to a run appends one event in the same transaction, so the events
are a complete, ordered account of what the run reserved, ran and spent. A write
either applies entirely or raises a typed error and changes nothing.
"""

from __future__ import annotations

import secrets
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Self

from orderwitness.ledger import schema
from orderwitness.ledger.budget import DIMENSIONS, Charge
from orderwitness.ledger.errors import (
    AdmissionConflictError,
    LedgerError,
    LedgerIntegrityError,
    UnknownRunError,
)
from orderwitness.ledger.records import (
    Admission,
    EventKind,
    LedgerEvent,
    RunPhase,
    RunState,
    canonical_json,
    digest,
)
from orderwitness.models.enums import Verdict

Clock = Callable[[], int]
"""Wall-clock time in milliseconds since the epoch. Deadlines must survive restarts."""


def wall_clock_ms() -> int:
    return time.time_ns() // 1_000_000


BINDING = ("task_hash", "source_sha", "image", "policy_hash")

_RUN_COLUMNS = (
    "id, tenant, job_key, task_hash, source_sha, image, policy_hash, phase, admitted_ms,"
    " search_deadline_ms, deadline_ms, " + ", ".join(f"limit_{name}" for name in DIMENSIONS)
)
_PLACEHOLDERS = ", ".join("?" * (11 + len(DIMENSIONS)))
_INSERT_RUN = f"INSERT INTO runs ({_RUN_COLUMNS}) VALUES ({_PLACEHOLDERS})"  # noqa: S608 - constant names


class Ledger:
    """The authoritative record of every run's budget, lease, attempts and events."""

    def __init__(self, connection: sqlite3.Connection, clock: Clock) -> None:
        self._db = connection
        self._clock = clock

    @classmethod
    def open(cls, path: Path, *, clock: Clock = wall_clock_ms) -> Self:
        """Open the ledger at ``path``, creating an empty one if the file is new."""
        connection = sqlite3.connect(path, isolation_level=None, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")
        ledger = cls(connection, clock)
        ledger._migrate()
        return ledger

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _migrate(self) -> None:
        with self._write() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == schema.SCHEMA_VERSION:
                return
            if version != 0 or db.execute("SELECT count(*) FROM sqlite_schema").fetchone()[0]:
                raise LedgerError(
                    f"unsupported ledger schema {version}; this build reads {schema.SCHEMA_VERSION}"
                )
            for statement in schema.statements():
                db.execute(statement)
            db.execute(f"PRAGMA user_version = {schema.SCHEMA_VERSION}")

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        """One immediate transaction: the write lock is taken before anything is read."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield self._db
        except sqlite3.IntegrityError as error:
            self._db.execute("ROLLBACK")
            raise LedgerIntegrityError(str(error)) from error
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        else:
            self._db.execute("COMMIT")

    def now(self) -> int:
        return self._clock()

    # Admission ---------------------------------------------------------------

    def admit(self, admission: Admission) -> RunState:
        """Admit a job, or return the run already admitted under the same tenant and job key.

        The deadline is fixed here, as absolute time, so no restart can move it.
        """
        now = self._clock()
        with self._write() as db:
            row = db.execute(
                "SELECT * FROM runs WHERE tenant = ? AND job_key = ?",
                (admission.tenant, admission.job_key),
            ).fetchone()
            if row is not None:
                differing = [name for name in BINDING if row[name] != getattr(admission, name)]
                if differing:
                    raise AdmissionConflictError(
                        f"job key already admitted as run {row['id']} with a different "
                        + ", ".join(differing)
                    )
                return self._state(db, row["id"])
            run_id = "r" + secrets.token_hex(8)
            budget = admission.budget
            deadline = now + budget.deadline_ms
            search_deadline = deadline - budget.verifier_reserve_ms
            limits = budget.limits.amounts()
            db.execute(
                _INSERT_RUN,
                (
                    run_id,
                    admission.tenant,
                    admission.job_key,
                    admission.task_hash,
                    admission.source_sha,
                    admission.image,
                    admission.policy_hash,
                    RunPhase.QUEUED.value,
                    now,
                    search_deadline,
                    deadline,
                    *limits,
                ),
            )
            self._append(
                db,
                run_id,
                EventKind.ADMITTED,
                fence=0,
                payload={
                    "tenant": admission.tenant,
                    "job_key": admission.job_key,
                    **{name: getattr(admission, name) for name in BINDING},
                    "limits": budget.limits.model_dump(),
                    "search_deadline_ms": search_deadline,
                    "deadline_ms": deadline,
                },
            )
            return self._state(db, run_id)

    # Reading -----------------------------------------------------------------

    def run(self, run_id: str) -> RunState:
        return self._state(self._db, run_id)

    def runs(self) -> tuple[RunState, ...]:
        ids = [
            row["id"] for row in self._db.execute("SELECT id FROM runs ORDER BY admitted_ms, id")
        ]
        return tuple(self._state(self._db, run_id) for run_id in ids)

    def events(self, run_id: str) -> tuple[LedgerEvent, ...]:
        self._state(self._db, run_id)
        rows = self._db.execute("SELECT * FROM events WHERE run_id = ? ORDER BY seq", (run_id,))
        return tuple(
            LedgerEvent(
                run_id=row["run_id"],
                seq=row["seq"],
                kind=EventKind(row["kind"]),
                fence=row["fence"],
                attempt_key=row["attempt_key"],
                payload=row["payload"],
                payload_digest=row["payload_digest"],
                at_ms=row["at_ms"],
            )
            for row in rows
        )

    # Internals ---------------------------------------------------------------

    def _row(self, db: sqlite3.Connection, run_id: str) -> sqlite3.Row:
        query = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
        row: sqlite3.Row | None = query.fetchone()
        if row is None:
            raise UnknownRunError(f"no run {run_id!r} in this ledger")
        return row

    def _state(self, db: sqlite3.Connection, run_id: str) -> RunState:
        row = self._row(db, run_id)
        last_seq = db.execute(
            "SELECT COALESCE(MAX(seq), 0) FROM events WHERE run_id = ?", (run_id,)
        ).fetchone()[0]
        return RunState(
            run_id=row["id"],
            tenant=row["tenant"],
            job_key=row["job_key"],
            task_hash=row["task_hash"],
            source_sha=row["source_sha"],
            image=row["image"],
            policy_hash=row["policy_hash"],
            phase=RunPhase(row["phase"]),
            verdict=Verdict(row["verdict"]) if row["verdict"] is not None else None,
            fence=row["fence"],
            lease_owner=row["lease_owner"],
            lease_until_ms=row["lease_until_ms"],
            admitted_ms=row["admitted_ms"],
            deadline_ms=row["deadline_ms"],
            search_deadline_ms=row["search_deadline_ms"],
            limits=_charge(row, "limit"),
            spent=_charge(row, "spent"),
            reserved=_charge(row, "reserved"),
            last_seq=last_seq,
        )

    def _append(
        self,
        db: sqlite3.Connection,
        run_id: str,
        kind: EventKind,
        *,
        fence: int,
        payload: dict[str, Any],
        attempt_key: str | None = None,
    ) -> None:
        """Append the run's next event; the database refuses a gap or a reused number."""
        text = canonical_json(payload)
        db.execute(
            "INSERT INTO events (run_id, seq, kind, fence, attempt_key, payload, payload_digest,"
            " at_ms) VALUES (?, (SELECT COALESCE(MAX(seq), 0) + 1 FROM events WHERE run_id = ?),"
            " ?, ?, ?, ?, ?, ?)",
            (run_id, run_id, kind.value, fence, attempt_key, text, digest(text), self._clock()),
        )


def _charge(row: sqlite3.Row, prefix: str) -> Charge:
    return Charge.of([row[f"{prefix}_{name}"] for name in DIMENSIONS])
