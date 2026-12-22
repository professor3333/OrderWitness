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
from orderwitness.ledger.budget import DIMENSIONS, ZERO, Charge
from orderwitness.ledger.errors import (
    AdmissionConflictError,
    AttemptError,
    BudgetExceededError,
    CancelledError,
    DeadlineExceededError,
    DeliveryConflictError,
    LeaseHeldError,
    LedgerError,
    LedgerIntegrityError,
    PhaseError,
    RunClosedError,
    StaleLeaseError,
    UnknownRunError,
)
from orderwitness.ledger.records import (
    ADVANCES,
    ANYTIME_VERDICTS,
    CLOSING_VERDICTS,
    RESERVING_PHASES,
    Admission,
    Approval,
    Attempt,
    AttemptKind,
    AttemptState,
    Cancellation,
    Delivery,
    EventKind,
    Fetch,
    FetchCode,
    IntakeCode,
    Lease,
    LedgerEvent,
    Publication,
    PublicationState,
    RunPhase,
    RunState,
    Snapshot,
    SnapshotCode,
    canonical_json,
    digest,
    shape_error,
)
from orderwitness.models.enums import Verdict
from orderwitness.telemetry.spans import event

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
_MOVE = (
    "UPDATE runs SET "  # noqa: S608 - constant names
    + ", ".join(
        f"reserved_{name} = reserved_{name} + ? - ?, spent_{name} = spent_{name} + ?"
        for name in DIMENSIONS
    )
    + " WHERE id = ?"
)


class Ledger:
    """The authoritative record of every run's budget, lease, attempts and events."""

    def __init__(
        self, connection: sqlite3.Connection, clock: Clock, *, reading: int | None = None
    ) -> None:
        self._db = connection
        self._clock = clock
        self._reading = reading
        """The schema version of a ledger opened only to read it, or None."""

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

    @classmethod
    def read(cls, path: Path, *, clock: Clock = wall_clock_ms) -> Self:
        """Open an existing ledger only to read it: nothing is created, upgraded or written.

        The connection may not change the database, so a worker can go on writing while it is
        read. An older ledger is read as it is: version 1 has no cancellation requests, and
        versions 1 and 2 have no deliveries.
        """
        if not path.is_file():
            raise LedgerError(f"{path} is not a ledger: there is no such file")
        connection = sqlite3.connect(
            f"{path.resolve().as_uri()}?mode=rw", uri=True, isolation_level=None, timeout=10.0
        )
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only = ON")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
        except sqlite3.DatabaseError as error:
            connection.close()
            raise LedgerError(f"{path} is not a ledger: {error}") from error
        if not 1 <= version <= schema.SCHEMA_VERSION:
            connection.close()
            raise LedgerError(
                f"{path} is not a ledger this build reads: schema {version}, and this build reads"
                f" versions 1 to {schema.SCHEMA_VERSION}"
            )
        return cls(connection, clock, reading=version)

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
            empty = not db.execute("SELECT count(*) FROM sqlite_schema").fetchone()[0]
            if version == 0 and empty:
                added = schema.statements()
            elif 1 <= version < schema.SCHEMA_VERSION:
                added = schema.upgrade(version)
            else:
                raise LedgerError(
                    f"unsupported ledger schema {version}; this build reads {schema.SCHEMA_VERSION}"
                    " and opens older ledgers from version 1"
                )
            for statement in added:
                db.execute(statement)
            db.execute(f"PRAGMA user_version = {schema.SCHEMA_VERSION}")

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        """One immediate transaction: the write lock is taken before anything is read."""
        if self._reading is not None:
            raise LedgerError("this ledger was opened only to read it")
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

    # Leases and lifecycle ----------------------------------------------------

    def claim(self, run_id: str, worker: str, *, ttl_ms: int) -> Lease:
        """Take the run's lease under a new fence, unless another worker's lease is still live.

        Every claim increments the fence, a restarted worker's own included, so anything a
        previous holder still tries to write is refused as stale.
        """
        if ttl_ms <= 0:
            raise ValueError("a lease needs a positive time to live")
        now = self._clock()
        with self._write() as db:
            row = self._row(db, run_id)
            if row["phase"] == RunPhase.CLOSED:
                raise RunClosedError(f"run {run_id} is closed")
            owner, until = row["lease_owner"], row["lease_until_ms"]
            if owner is not None and owner != worker and until is not None and until > now:
                raise LeaseHeldError(f"{owner} holds run {run_id} for another {until - now} ms")
            fence = row["fence"] + 1
            until = now + ttl_ms
            db.execute(
                "UPDATE runs SET fence = ?, lease_owner = ?, lease_until_ms = ? WHERE id = ?",
                (fence, worker, until, run_id),
            )
            self._append(
                db,
                run_id,
                EventKind.LEASE_CLAIMED,
                fence=fence,
                payload={"worker": worker, "until_ms": until, "previous_owner": owner},
            )
        return Lease(run_id=run_id, worker=worker, fence=fence, until_ms=until)

    def renew(self, lease: Lease, *, ttl_ms: int) -> Lease:
        """Extend a live lease. The fence stays the same, so renewal is not logged as an event."""
        if ttl_ms <= 0:
            raise ValueError("a lease needs a positive time to live")
        now = self._clock()
        with self._write() as db:
            self._held(db, lease, now)
            until = now + ttl_ms
            db.execute("UPDATE runs SET lease_until_ms = ? WHERE id = ?", (until, lease.run_id))
        return lease.model_copy(update={"until_ms": until})

    def advance(self, lease: Lease, phase: RunPhase) -> RunState:
        """Move the run along its lifecycle; closing is :meth:`conclude`."""
        now = self._clock()
        with self._write() as db:
            current = RunPhase(self._held(db, lease, now)["phase"])
            if phase not in ADVANCES[current]:
                raise PhaseError(f"a run cannot go from {current} to {phase}")
            db.execute("UPDATE runs SET phase = ? WHERE id = ?", (phase.value, lease.run_id))
            self._append(
                db,
                lease.run_id,
                EventKind.PHASE_CHANGED,
                fence=lease.fence,
                payload={"from": current.value, "to": phase.value},
            )
            state = self._state(db, lease.run_id)
        event("ow.transition", {"ow.phase_before": current.value, "ow.phase_after": phase.value})
        return state

    def conclude(self, lease: Lease, verdict: Verdict, *, reason: str) -> RunState:
        """Close the run with its verdict. Every attempt must be settled first.

        Evidence verdicts close a run from the phase that reached them; cancellation,
        staleness and a policy denial may close it from any open phase.
        """
        now = self._clock()
        with self._write() as db:
            current = RunPhase(self._held(db, lease, now)["phase"])
            if verdict not in CLOSING_VERDICTS.get(current, frozenset()) | ANYTIME_VERDICTS:
                raise PhaseError(f"a run in {current} cannot close as {verdict}")
            open_keys = [
                row["key"]
                for row in db.execute(
                    "SELECT key FROM attempts WHERE run_id = ?"
                    " AND state IN ('reserved', 'dispatched') ORDER BY reserved_ms, key",
                    (lease.run_id,),
                )
            ]
            if open_keys:
                raise AttemptError(f"settle these attempts first: {', '.join(open_keys)}")
            db.execute(
                "UPDATE runs SET phase = 'closed', verdict = ?, lease_owner = NULL,"
                " lease_until_ms = NULL WHERE id = ?",
                (verdict.value, lease.run_id),
            )
            self._append(
                db,
                lease.run_id,
                EventKind.CLOSED,
                fence=lease.fence,
                payload={"from": current.value, "verdict": verdict.value, "reason": reason},
            )
            state = self._state(db, lease.run_id)
        event(
            "ow.transition",
            {
                "ow.phase_before": current.value,
                "ow.phase_after": RunPhase.CLOSED.value,
                "ow.verdict": verdict.value,
            },
        )
        return state

    def request_cancel(self, run_id: str, *, reason: str) -> Cancellation:
        """Ask for the run to stop. Anyone may, without its lease (ADR 0027).

        The request spends nothing and moves no phase; from then on the run reserves
        nothing, so its worker stops before its next paid step. Asking again returns the
        first request. A closed run with no request refuses one.
        """
        request = Cancellation(run_id=run_id, requested_ms=self._clock(), fence=0, reason=reason)
        with self._write() as db:
            row = self._row(db, run_id)
            found = self._cancellation(db, run_id)
            if found is not None:
                return found
            if row["phase"] == RunPhase.CLOSED:
                raise RunClosedError(f"run {run_id} is closed as {row['verdict']}")
            request = request.model_copy(update={"fence": row["fence"]})
            db.execute(
                "INSERT INTO cancellations (run_id, requested_ms, fence, reason)"
                " VALUES (?, ?, ?, ?)",
                (run_id, request.requested_ms, request.fence, request.reason),
            )
            return request

    def cancellation(self, run_id: str) -> Cancellation | None:
        """The run's cancellation request, if it has one."""
        self._row(self._db, run_id)
        return self._cancellation(self._db, run_id)

    # Deliveries --------------------------------------------------------------

    def record_delivery(self, delivery: Delivery) -> tuple[Delivery, bool]:
        """Store a signed delivery with its answer, before the answer is given (ADR 0031).

        Returns the stored delivery and whether it is new. A delivery ID stored before gets
        its first answer back and nothing is written; with another body it is a conflict. A
        recording of a run attempt another delivery recorded is stored as already recorded,
        naming that delivery. The ledger's clock stamps the time it was received.
        """
        with self._write() as db:
            found = self._delivery(db, delivery.installation, delivery.delivery_id)
            if found is not None:
                if found.body_sha256 != delivery.body_sha256:
                    raise DeliveryConflictError(
                        f"delivery {delivery.delivery_id} was received before with another body"
                    )
                return found, False
            stored = delivery.model_copy(update={"received_ms": self._clock()})
            if stored.code is IntakeCode.RECORDED:
                first = db.execute(
                    "SELECT delivery_id FROM deliveries WHERE code = 'recorded'"
                    " AND repository_id = ? AND workflow_run_id = ? AND run_attempt = ?",
                    (stored.repository_id, stored.workflow_run_id, stored.run_attempt),
                ).fetchone()
                if first is not None:
                    stored = stored.model_copy(
                        update={
                            "code": IntakeCode.ALREADY_RECORDED,
                            "reason": (
                                f"run {stored.workflow_run_id} attempt {stored.run_attempt} was"
                                f" recorded from delivery {first['delivery_id']}"
                            ),
                        }
                    )
            db.execute(
                "INSERT INTO deliveries (installation, delivery_id, received_ms, event,"
                " body_sha256, code, reason, repository_id, sha, workflow_run_id, run_attempt)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    stored.installation,
                    stored.delivery_id,
                    stored.received_ms,
                    stored.event,
                    stored.body_sha256,
                    stored.code.value,
                    stored.reason,
                    stored.repository_id,
                    stored.sha,
                    stored.workflow_run_id,
                    stored.run_attempt,
                ),
            )
            return stored, True

    def delivery(self, installation: int, delivery_id: str) -> Delivery | None:
        """The stored answer to one delivery, if it was stored."""
        return self._delivery(self._db, installation, delivery_id)

    def deliveries(self) -> tuple[Delivery, ...]:
        """Every stored delivery, in the order received."""
        if self._reading is not None and self._reading < 3:
            return ()
        rows = self._db.execute("SELECT * FROM deliveries ORDER BY received_ms, rowid")
        return tuple(_delivery(row) for row in rows)

    def record_fetch(self, fetch: Fetch) -> tuple[Fetch, bool]:
        """Store what fetching a recorded delivery's stream gave (ADR 0034).

        Returns the stored fetch and whether it is new: a delivery is fetched once, and a
        second record keeps the first. Only a delivery stored as recorded can be fetched.
        The ledger's clock stamps the time.
        """
        with self._write() as db:
            delivery = self._delivery(db, fetch.installation, fetch.delivery_id)
            if delivery is None or delivery.code is not IntakeCode.RECORDED:
                raise LedgerError(
                    f"delivery {fetch.delivery_id} is not a recorded delivery of installation"
                    f" {fetch.installation}"
                )
            found = self._fetch(db, fetch.installation, fetch.delivery_id)
            if found is not None:
                return found, False
            stored = fetch.model_copy(update={"fetched_ms": self._clock()})
            db.execute(
                "INSERT INTO fetches (installation, delivery_id, fetched_ms, code, reason, status,"
                " stream_sha256, incident_digest) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    stored.installation,
                    stored.delivery_id,
                    stored.fetched_ms,
                    stored.code.value,
                    stored.reason,
                    stored.status,
                    stored.stream_sha256,
                    stored.incident_digest,
                ),
            )
            return stored, True

    def fetch(self, installation: int, delivery_id: str) -> Fetch | None:
        """What fetching one delivery's stream gave, if it was fetched."""
        return self._fetch(self._db, installation, delivery_id)

    def fetches(self) -> tuple[Fetch, ...]:
        """Every fetch, in the order made."""
        if self._reading is not None and self._reading < 4:
            return ()
        rows = self._db.execute("SELECT * FROM fetches ORDER BY fetched_ms, rowid")
        return tuple(_fetch(row) for row in rows)

    def unfetched(self) -> tuple[Delivery, ...]:
        """Recorded deliveries whose stream has not been fetched, in the order received."""
        recorded = [d for d in self.deliveries() if d.code is IntakeCode.RECORDED]
        if self._reading is not None and self._reading < 4:
            return tuple(recorded)
        done = {
            (row["installation"], row["delivery_id"])
            for row in self._db.execute("SELECT installation, delivery_id FROM fetches")
        }
        return tuple(d for d in recorded if (d.installation, d.delivery_id) not in done)

    def _fetch(self, db: sqlite3.Connection, installation: int, delivery_id: str) -> Fetch | None:
        if self._reading is not None and self._reading < 4:
            return None
        row = db.execute(
            "SELECT * FROM fetches WHERE installation = ? AND delivery_id = ?",
            (installation, delivery_id),
        ).fetchone()
        return None if row is None else _fetch(row)

    def _delivery(
        self, db: sqlite3.Connection, installation: int, delivery_id: str
    ) -> Delivery | None:
        if self._reading is not None and self._reading < 3:
            return None
        row = db.execute(
            "SELECT * FROM deliveries WHERE installation = ? AND delivery_id = ?",
            (installation, delivery_id),
        ).fetchone()
        return None if row is None else _delivery(row)

    # Snapshots of a captured delivery's commit (ADR 0036) --------------------

    def record_snapshot(self, snapshot: Snapshot) -> Snapshot:
        """Append one attempt to snapshot a commit's source, numbered and timed by the ledger.

        A commit whose snapshot is settled, by an attempt that was not a refusal, takes no
        more attempts. The commit must be one a captured delivery of the installation names.
        """
        with self._write() as db:
            named = db.execute(
                "SELECT 1 FROM deliveries JOIN fetches USING (installation, delivery_id)"
                " WHERE installation = ? AND repository_id = ? AND sha = ? AND fetches.code = ?",
                (snapshot.installation, snapshot.repository_id, snapshot.sha, FetchCode.CAPTURED),
            ).fetchone()
            if named is None:
                raise LedgerError(
                    f"commit {snapshot.sha[:12]} of repository {snapshot.repository_id} is not"
                    f" named by a captured delivery of installation {snapshot.installation}"
                )
            latest = self._snapshot(db, snapshot.repository_id, snapshot.sha)
            if latest is not None and latest.code is not SnapshotCode.REFUSED:
                raise LedgerError(
                    f"commit {snapshot.sha[:12]} of repository {snapshot.repository_id} is"
                    f" settled: {latest.code}"
                )
            stored = snapshot.model_copy(
                update={
                    "sequence": 1 + db.execute("SELECT count(*) FROM snapshots").fetchone()[0],
                    "attempted_ms": self._clock(),
                }
            )
            db.execute(
                "INSERT INTO snapshots (sequence, repository_id, sha, installation, attempted_ms,"
                " code, reason, status, tree_sha256, files) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    stored.sequence,
                    snapshot.repository_id,
                    snapshot.sha,
                    snapshot.installation,
                    stored.attempted_ms,
                    snapshot.code.value,
                    snapshot.reason,
                    snapshot.status,
                    snapshot.tree_sha256,
                    snapshot.files,
                ),
            )
            return stored

    def snapshots(self) -> tuple[Snapshot, ...]:
        """Every attempt to snapshot a commit, in the order made."""
        if self._reading is not None and self._reading < 6:
            return ()
        rows = self._db.execute("SELECT * FROM snapshots ORDER BY sequence")
        return tuple(_snapshot(row) for row in rows)

    def snapshot(self, repository_id: int, sha: str) -> Snapshot | None:
        """The latest attempt to snapshot one commit, if any."""
        return self._snapshot(self._db, repository_id, sha)

    def unsnapshotted(self) -> tuple[Delivery, ...]:
        """For each commit a captured delivery names and no settled snapshot covers, the first
        such delivery, in the order received. A commit whose latest attempt was refused is here.
        """
        captured = {
            (fetch.installation, fetch.delivery_id)
            for fetch in self.fetches()
            if fetch.code is FetchCode.CAPTURED
        }
        found: dict[tuple[int, str], Delivery] = {}
        for delivery in self.deliveries():
            if (delivery.installation, delivery.delivery_id) not in captured:
                continue
            if delivery.repository_id is None or delivery.sha is None:
                continue
            commit = (delivery.repository_id, delivery.sha)
            latest = self.snapshot(*commit)
            if latest is None or latest.code is SnapshotCode.REFUSED:
                found.setdefault(commit, delivery)
        return tuple(found.values())

    def _snapshot(self, db: sqlite3.Connection, repository_id: int, sha: str) -> Snapshot | None:
        if self._reading is not None and self._reading < 6:
            return None
        row = db.execute(
            "SELECT * FROM snapshots WHERE repository_id = ? AND sha = ?"
            " ORDER BY sequence DESC LIMIT 1",
            (repository_id, sha),
        ).fetchone()
        return None if row is None else _snapshot(row)

    # Approvals and publications (ADR 0035) -----------------------------------

    def approve_check(
        self, *, check_digest: str, repository: str, sha: str, approver: str, lasts_ms: int
    ) -> Approval:
        """Record the owner's approval to post one exact check, from now for ``lasts_ms``."""
        with self._write() as db:
            now = self._clock()
            approval = Approval(
                sequence=1 + db.execute("SELECT count(*) FROM approvals").fetchone()[0],
                check_digest=check_digest,
                repository=repository,
                sha=sha,
                approver=approver,
                approved_ms=now,
                expires_ms=now + lasts_ms,
            )
            db.execute(
                "INSERT INTO approvals (sequence, check_digest, repository, sha, approver,"
                " approved_ms, expires_ms) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    approval.sequence,
                    approval.check_digest,
                    approval.repository,
                    approval.sha,
                    approval.approver,
                    approval.approved_ms,
                    approval.expires_ms,
                ),
            )
            return approval

    def approvals(self) -> tuple[Approval, ...]:
        """Every approval, in the order given."""
        if self._reading is not None and self._reading < 5:
            return ()
        rows = self._db.execute("SELECT * FROM approvals ORDER BY sequence")
        return tuple(_approval(row) for row in rows)

    def approval_in_force(self, check_digest: str) -> Approval | None:
        """The latest approval of exactly this check, if it has not expired.

        A later approval supersedes the earlier ones, so a shorter one ends approval sooner.
        """
        return self._approval_in_force(self._db, check_digest)

    def dispatch_publication(
        self, *, check_digest: str, repository: str, repository_id: int, sha: str
    ) -> Publication:
        """Record that a check is about to be posted, before the request is sent.

        A check already recorded keeps its record: a dispatched one may already be on GitHub,
        and a published one is never posted again. An approval of exactly this check, for
        this repository and commit, must be in force.
        """
        with self._write() as db:
            self._approved(db, check_digest, repository, sha)
            found = self._publication(db, check_digest)
            if found is not None:
                return found
            publication = Publication(
                check_digest=check_digest,
                repository=repository,
                repository_id=repository_id,
                sha=sha,
                state=PublicationState.DISPATCHED,
                dispatched_ms=self._clock(),
            )
            db.execute(
                "INSERT INTO publications (check_digest, repository, repository_id, sha, state,"
                " dispatched_ms) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    publication.check_digest,
                    publication.repository,
                    publication.repository_id,
                    publication.sha,
                    publication.state.value,
                    publication.dispatched_ms,
                ),
            )
            return publication

    def record_published(
        self, check_digest: str, *, check_run_id: int, html_url: str | None
    ) -> Publication:
        """Record that GitHub has the dispatched check, under the approval now in force.

        A check already recorded as published keeps its first record.
        """
        with self._write() as db:
            found = self._publication(db, check_digest)
            if found is None:
                raise LedgerError(f"check {check_digest[:12]} was never dispatched")
            if found.state is PublicationState.PUBLISHED:
                return found
            approval = self._approved(db, check_digest, found.repository, found.sha)
            published = Publication(
                **{
                    **found.model_dump(),
                    "state": PublicationState.PUBLISHED,
                    "approval": approval.sequence,
                    "check_run_id": check_run_id,
                    "html_url": html_url,
                    "published_ms": self._clock(),
                }
            )
            db.execute(
                "UPDATE publications SET state = ?, approval = ?, check_run_id = ?, html_url = ?,"
                " published_ms = ? WHERE check_digest = ?",
                (
                    published.state.value,
                    published.approval,
                    published.check_run_id,
                    published.html_url,
                    published.published_ms,
                    check_digest,
                ),
            )
            return published

    def publication(self, check_digest: str) -> Publication | None:
        return self._publication(self._db, check_digest)

    def publications(self) -> tuple[Publication, ...]:
        """Every publication, in the order dispatched."""
        if self._reading is not None and self._reading < 5:
            return ()
        rows = self._db.execute("SELECT * FROM publications ORDER BY dispatched_ms, rowid")
        return tuple(_publication(row) for row in rows)

    def _approved(
        self, db: sqlite3.Connection, check_digest: str, repository: str, sha: str
    ) -> Approval:
        approval = self._approval_in_force(db, check_digest)
        if approval is None:
            raise LedgerError(f"no approval of check {check_digest[:12]} is in force")
        if (approval.repository, approval.sha) != (repository, sha):
            raise LedgerError(
                f"check {check_digest[:12]} was approved for {approval.repository} at"
                f" {approval.sha[:12]}, not {repository} at {sha[:12]}"
            )
        return approval

    def _approval_in_force(self, db: sqlite3.Connection, check_digest: str) -> Approval | None:
        if self._reading is not None and self._reading < 5:
            return None
        row = db.execute(
            "SELECT * FROM approvals WHERE check_digest = ? ORDER BY sequence DESC LIMIT 1",
            (check_digest,),
        ).fetchone()
        if row is None:
            return None
        latest = _approval(row)
        return latest if latest.in_force(self._clock()) else None

    def _publication(self, db: sqlite3.Connection, check_digest: str) -> Publication | None:
        if self._reading is not None and self._reading < 5:
            return None
        row = db.execute(
            "SELECT * FROM publications WHERE check_digest = ?", (check_digest,)
        ).fetchone()
        return None if row is None else _publication(row)

    # Attempts ----------------------------------------------------------------

    def reserve(
        self, lease: Lease, *, key: str, kind: AttemptKind, action_digest: str, worst: Charge
    ) -> Attempt:
        """Hold one action's worst case before anything runs. The new row is the durable outbox.

        Reserving the same key for the same action again returns the existing attempt, so a
        worker that derives its next action again after a crash holds one reservation, not two.
        """
        problem = shape_error(kind, worst)
        if problem is not None:
            raise AttemptError(problem)
        now = self._clock()
        with self._write() as db:
            row = self._held(db, lease, now)
            found = db.execute("SELECT * FROM attempts WHERE key = ?", (key,)).fetchone()
            if found is not None:
                existing = _attempt(found)
                if (existing.run_id, existing.kind, existing.action_digest, existing.worst) != (
                    lease.run_id,
                    kind,
                    action_digest,
                    worst,
                ):
                    raise AttemptError(f"dispatch key {key} already names another action")
                return existing
            phase = RunPhase(row["phase"])
            if phase not in RESERVING_PHASES:
                raise PhaseError(f"nothing is reserved while a run is {phase}")
            request = self._cancellation(db, lease.run_id)
            if request is not None:
                raise CancelledError(
                    f"run {lease.run_id} has a cancellation request; {request.closing_reason()}"
                )
            if now >= row["search_deadline_ms"]:
                raise DeadlineExceededError(
                    "the search deadline has passed; what remains is the verifier's reserve"
                )
            remaining = _charge(row, "limit") - _charge(row, "spent") - _charge(row, "reserved")
            short = remaining.short_of(worst)
            if short:
                raise BudgetExceededError(
                    f"the worst case does not fit in what remains: {', '.join(short)}", short
                )
            db.execute(
                "INSERT INTO attempts (key, run_id, kind, action_digest, state, fence, worst,"
                " reserved_ms) VALUES (?, ?, ?, ?, 'reserved', ?, ?, ?)",
                (
                    key,
                    lease.run_id,
                    kind.value,
                    action_digest,
                    lease.fence,
                    canonical_json(worst.model_dump()),
                    now,
                ),
            )
            self._move(db, lease.run_id, reserve=worst)
            self._append(
                db,
                lease.run_id,
                EventKind.RESERVED,
                fence=lease.fence,
                attempt_key=key,
                payload={
                    "kind": kind.value,
                    "action_digest": action_digest,
                    "worst": worst.model_dump(),
                },
            )
            return self._attempt(db, key)

    def dispatch(self, lease: Lease, key: str) -> Attempt:
        """Record that the effect is about to start. Call it before starting anything."""
        now = self._clock()
        with self._write() as db:
            self._held(db, lease, now)
            attempt = self._open_attempt(db, lease, key, AttemptState.RESERVED)
            if attempt.fence != lease.fence:
                raise AttemptError(
                    f"attempt {key} was reserved under fence {attempt.fence}; release it instead"
                )
            db.execute(
                "UPDATE attempts SET state = 'dispatched', dispatched_ms = ? WHERE key = ?",
                (now, key),
            )
            self._append(
                db,
                lease.run_id,
                EventKind.DISPATCHED,
                fence=lease.fence,
                attempt_key=key,
                payload={},
            )
            return self._attempt(db, key)

    def commit(self, lease: Lease, key: str, *, actual: Charge, receipt_digest: str) -> Attempt:
        """Record the receipt, once, and spend what the action actually cost.

        The current lease holder may commit an attempt dispatched under an earlier fence,
        which is how a resumed worker accounts for a receipt its predecessor left behind.
        """
        now = self._clock()
        with self._write() as db:
            self._held(db, lease, now)
            attempt = self._open_attempt(db, lease, key, AttemptState.DISPATCHED)
            over = attempt.worst.short_of(actual)
            if over:
                raise AttemptError(f"attempt {key} cost more than it reserved: {', '.join(over)}")
            twin = db.execute(
                "SELECT key FROM attempts WHERE run_id = ? AND receipt_digest = ?",
                (lease.run_id, receipt_digest),
            ).fetchone()
            if twin is not None:
                raise AttemptError(f"that receipt is already recorded for attempt {twin['key']}")
            db.execute(
                "UPDATE attempts SET state = 'committed', actual = ?, receipt_digest = ?,"
                " settled_ms = ? WHERE key = ?",
                (canonical_json(actual.model_dump()), receipt_digest, now, key),
            )
            self._move(db, lease.run_id, release=attempt.worst, spend=actual)
            self._append(
                db,
                lease.run_id,
                EventKind.COMMITTED,
                fence=lease.fence,
                attempt_key=key,
                payload={"actual": actual.model_dump(), "receipt_digest": receipt_digest},
            )
            return self._attempt(db, key)

    def release(self, lease: Lease, key: str) -> Attempt:
        """Return the reservation of an attempt that was never dispatched, so never ran."""
        now = self._clock()
        with self._write() as db:
            self._held(db, lease, now)
            attempt = self._open_attempt(db, lease, key, AttemptState.RESERVED)
            db.execute(
                "UPDATE attempts SET state = 'released', settled_ms = ? WHERE key = ?", (now, key)
            )
            self._move(db, lease.run_id, release=attempt.worst)
            self._append(
                db,
                lease.run_id,
                EventKind.RELEASED,
                fence=lease.fence,
                attempt_key=key,
                payload={"returned": attempt.worst.model_dump()},
            )
            return self._attempt(db, key)

    def lose(self, lease: Lease, key: str) -> Attempt:
        """Settle a dispatched attempt whose receipt never came back: it is charged in full.

        It may have run, and a paid request may have been billed, so the worst case is spent.
        """
        now = self._clock()
        with self._write() as db:
            self._held(db, lease, now)
            attempt = self._open_attempt(db, lease, key, AttemptState.DISPATCHED)
            db.execute(
                "UPDATE attempts SET state = 'lost', actual = ?, settled_ms = ? WHERE key = ?",
                (canonical_json(attempt.worst.model_dump()), now, key),
            )
            self._move(db, lease.run_id, release=attempt.worst, spend=attempt.worst)
            self._append(
                db,
                lease.run_id,
                EventKind.LOST,
                fence=lease.fence,
                attempt_key=key,
                payload={"charged": attempt.worst.model_dump()},
            )
            return self._attempt(db, key)

    # Reading -----------------------------------------------------------------

    def attempt(self, key: str) -> Attempt:
        return self._attempt(self._db, key)

    def attempts(
        self, run_id: str, states: frozenset[AttemptState] | None = None
    ) -> tuple[Attempt, ...]:
        """The run's attempts in the order they were reserved, optionally only some states."""
        self._row(self._db, run_id)
        rows = self._db.execute("SELECT * FROM attempts WHERE run_id = ? ORDER BY rowid", (run_id,))
        found = (_attempt(row) for row in rows)
        return tuple(a for a in found if states is None or a.state in states)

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

    def _attempt(self, db: sqlite3.Connection, key: str) -> Attempt:
        row = db.execute("SELECT * FROM attempts WHERE key = ?", (key,)).fetchone()
        if row is None:
            raise AttemptError(f"no attempt {key!r} in this ledger")
        return _attempt(row)

    def _open_attempt(
        self, db: sqlite3.Connection, lease: Lease, key: str, expected: AttemptState
    ) -> Attempt:
        attempt = self._attempt(db, key)
        if attempt.run_id != lease.run_id:
            raise AttemptError(f"attempt {key} belongs to run {attempt.run_id}")
        if attempt.state is not expected:
            raise AttemptError(f"attempt {key} is {attempt.state}, not {expected}")
        return attempt

    def _move(
        self,
        db: sqlite3.Connection,
        run_id: str,
        *,
        reserve: Charge = ZERO,
        release: Charge = ZERO,
        spend: Charge = ZERO,
    ) -> None:
        params: list[int | str] = []
        for held, returned, spent in zip(
            reserve.amounts(), release.amounts(), spend.amounts(), strict=True
        ):
            params += [held, returned, spent]
        db.execute(_MOVE, (*params, run_id))

    def _cancellation(self, db: sqlite3.Connection, run_id: str) -> Cancellation | None:
        if self._reading == 1:
            return None
        row = db.execute("SELECT * FROM cancellations WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        return Cancellation(
            run_id=row["run_id"],
            requested_ms=row["requested_ms"],
            fence=row["fence"],
            reason=row["reason"],
        )

    def _row(self, db: sqlite3.Connection, run_id: str) -> sqlite3.Row:
        query = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
        row: sqlite3.Row | None = query.fetchone()
        if row is None:
            raise UnknownRunError(f"no run {run_id!r} in this ledger")
        return row

    def _held(self, db: sqlite3.Connection, lease: Lease, now: int) -> sqlite3.Row:
        """The run's row if ``lease`` is its current, unexpired lease; otherwise a typed refusal."""
        row = self._row(db, lease.run_id)
        if row["phase"] == RunPhase.CLOSED:
            raise RunClosedError(f"run {lease.run_id} is closed")
        if row["fence"] != lease.fence or row["lease_owner"] != lease.worker:
            raise StaleLeaseError(
                f"fence {lease.fence} of {lease.worker} was superseded by fence {row['fence']}"
                f" of {row['lease_owner']}"
            )
        if row["lease_until_ms"] <= now:
            raise StaleLeaseError(f"the lease of {lease.worker} expired at {row['lease_until_ms']}")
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


def _attempt(row: sqlite3.Row) -> Attempt:
    return Attempt(
        key=row["key"],
        run_id=row["run_id"],
        kind=AttemptKind(row["kind"]),
        action_digest=row["action_digest"],
        state=AttemptState(row["state"]),
        fence=row["fence"],
        worst=Charge.model_validate_json(row["worst"]),
        actual=Charge.model_validate_json(row["actual"]) if row["actual"] is not None else None,
        receipt_digest=row["receipt_digest"],
        reserved_ms=row["reserved_ms"],
        dispatched_ms=row["dispatched_ms"],
        settled_ms=row["settled_ms"],
    )


def _fetch(row: sqlite3.Row) -> Fetch:
    return Fetch(
        installation=row["installation"],
        delivery_id=row["delivery_id"],
        fetched_ms=row["fetched_ms"],
        code=FetchCode(row["code"]),
        reason=row["reason"],
        status=row["status"],
        stream_sha256=row["stream_sha256"],
        incident_digest=row["incident_digest"],
    )


def _snapshot(row: sqlite3.Row) -> Snapshot:
    return Snapshot(
        sequence=row["sequence"],
        repository_id=row["repository_id"],
        sha=row["sha"],
        installation=row["installation"],
        attempted_ms=row["attempted_ms"],
        code=SnapshotCode(row["code"]),
        reason=row["reason"],
        status=row["status"],
        tree_sha256=row["tree_sha256"],
        files=row["files"],
    )


def _approval(row: sqlite3.Row) -> Approval:
    return Approval(
        sequence=row["sequence"],
        check_digest=row["check_digest"],
        repository=row["repository"],
        sha=row["sha"],
        approver=row["approver"],
        approved_ms=row["approved_ms"],
        expires_ms=row["expires_ms"],
    )


def _publication(row: sqlite3.Row) -> Publication:
    return Publication(
        check_digest=row["check_digest"],
        repository=row["repository"],
        repository_id=row["repository_id"],
        sha=row["sha"],
        state=PublicationState(row["state"]),
        dispatched_ms=row["dispatched_ms"],
        approval=row["approval"],
        check_run_id=row["check_run_id"],
        html_url=row["html_url"],
        published_ms=row["published_ms"],
    )


def _delivery(row: sqlite3.Row) -> Delivery:
    return Delivery(
        installation=row["installation"],
        delivery_id=row["delivery_id"],
        received_ms=row["received_ms"],
        event=row["event"],
        body_sha256=row["body_sha256"],
        code=IntakeCode(row["code"]),
        reason=row["reason"],
        repository_id=row["repository_id"],
        sha=row["sha"],
        workflow_run_id=row["workflow_run_id"],
        run_attempt=row["run_attempt"],
    )
