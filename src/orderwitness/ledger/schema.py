"""The ledger's SQLite schema: the blueprint's storage contract, enforced by the database too.

The Python layer checks every rule before it writes. Constraints and triggers check
the most important ones again, so a bug above cannot overspend, rewrite history or
reopen a closed run.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum

from orderwitness.ledger.budget import DIMENSIONS
from orderwitness.ledger.records import (
    APPROVER_MAX,
    CANCEL_REASON_MAX,
    DELIVERY_REASON_MAX,
    MAX_APPROVAL_MS,
    UNSTORED,
    AttemptKind,
    AttemptState,
    EventKind,
    FetchCode,
    IntakeCode,
    PublicationState,
    RunPhase,
    SnapshotCode,
)
from orderwitness.models.enums import Verdict

SCHEMA_VERSION = 6
"""Stored in SQLite's ``user_version``.

Version 2 added cancellation requests (ADR 0027), version 3 webhook deliveries (ADR 0031),
version 4 fetches of a delivery's stream (ADR 0034), version 5 approvals and publications of
advisory checks (ADR 0035), and version 6 snapshots of a captured delivery's commit (ADR 0036).
"""


def _one_of(column: str, values: Iterable[StrEnum]) -> str:
    return f"{column} IN ({', '.join(repr(v.value) for v in values)})"


def _runs() -> str:
    columns = [
        "id TEXT PRIMARY KEY",
        "tenant TEXT NOT NULL",
        "job_key TEXT NOT NULL",
        "task_hash TEXT NOT NULL",
        "source_sha TEXT NOT NULL",
        "image TEXT NOT NULL",
        "policy_hash TEXT NOT NULL",
        f"phase TEXT NOT NULL CHECK ({_one_of('phase', RunPhase)})",
        f"verdict TEXT CHECK (verdict IS NULL OR {_one_of('verdict', Verdict)})",
        "fence INTEGER NOT NULL DEFAULT 0 CHECK (fence >= 0)",
        "lease_owner TEXT",
        "lease_until_ms INTEGER",
        "admitted_ms INTEGER NOT NULL",
        "search_deadline_ms INTEGER NOT NULL",
        "deadline_ms INTEGER NOT NULL",
    ]
    constraints = [
        "UNIQUE (tenant, job_key)",
        "CHECK (admitted_ms < search_deadline_ms AND search_deadline_ms < deadline_ms)",
        "CHECK ((phase = 'closed') = (verdict IS NOT NULL))",
    ]
    for name in DIMENSIONS:
        columns += [
            f"limit_{name} INTEGER NOT NULL CHECK (limit_{name} >= 0)",
            f"spent_{name} INTEGER NOT NULL DEFAULT 0 CHECK (spent_{name} >= 0)",
            f"reserved_{name} INTEGER NOT NULL DEFAULT 0 CHECK (reserved_{name} >= 0)",
        ]
        constraints.append(f"CHECK (spent_{name} + reserved_{name} <= limit_{name})")
    return "CREATE TABLE runs (\n  " + ",\n  ".join(columns + constraints) + "\n) STRICT"


def _abort(name: str, when: str, message: str) -> str:
    if "'" in message:
        raise ValueError(f"a trigger message is an SQL string and cannot hold a quote: {message}")
    return f"CREATE TRIGGER {name} {when}\nBEGIN SELECT RAISE(ABORT, '{message}'); END"


def _run_triggers() -> list[str]:
    fixed = ", ".join(
        [
            "id",
            "tenant",
            "job_key",
            "task_hash",
            "source_sha",
            "image",
            "policy_hash",
            "admitted_ms",
            "search_deadline_ms",
            "deadline_ms",
        ]
        + [f"limit_{name}" for name in DIMENSIONS]
    )
    spent_drops = " OR ".join(f"NEW.spent_{name} < OLD.spent_{name}" for name in DIMENSIONS)
    return [
        _abort(
            "runs_binding_is_final",
            f"BEFORE UPDATE OF {fixed} ON runs",
            "a run is bound to its inputs, deadline and limits at admission",
        ),
        _abort(
            "runs_spending_never_decreases",
            f"BEFORE UPDATE ON runs WHEN {spent_drops}",
            "spending never decreases",
        ),
        _abort(
            "runs_fence_never_decreases",
            "BEFORE UPDATE OF fence ON runs WHEN NEW.fence < OLD.fence",
            "a fence never decreases",
        ),
        _abort(
            "runs_closed_are_final",
            "BEFORE UPDATE ON runs WHEN OLD.phase = 'closed'",
            "a closed run is final",
        ),
        _abort("runs_are_kept", "BEFORE DELETE ON runs", "runs are never deleted"),
    ]


ATTEMPTS = f"""CREATE TABLE attempts (
  key TEXT PRIMARY KEY,
  run_id TEXT NOT NULL REFERENCES runs(id),
  kind TEXT NOT NULL CHECK ({_one_of("kind", AttemptKind)}),
  action_digest TEXT NOT NULL,
  state TEXT NOT NULL CHECK ({_one_of("state", AttemptState)}),
  fence INTEGER NOT NULL CHECK (fence >= 1),
  worst TEXT NOT NULL CHECK (json_valid(worst)),
  actual TEXT CHECK (actual IS NULL OR json_valid(actual)),
  receipt_digest TEXT,
  reserved_ms INTEGER NOT NULL,
  dispatched_ms INTEGER,
  settled_ms INTEGER,
  UNIQUE (run_id, receipt_digest),
  CHECK ((state = 'committed') = (receipt_digest IS NOT NULL)),
  CHECK ((state IN ('committed', 'lost')) = (actual IS NOT NULL))
) STRICT"""

ATTEMPT_TRIGGERS = [
    _abort(
        "attempts_identity_is_final",
        "BEFORE UPDATE OF key, run_id, kind, action_digest, fence, worst, reserved_ms ON attempts",
        "an attempt is bound to its action and worst case when reserved",
    ),
    _abort(
        "attempts_settled_are_final",
        "BEFORE UPDATE ON attempts WHEN OLD.state IN ('committed', 'released', 'lost')",
        "a settled attempt is immutable",
    ),
    _abort(
        "attempts_move_forward",
        "BEFORE UPDATE OF state ON attempts WHEN NOT ("
        "(OLD.state = 'reserved' AND NEW.state IN ('dispatched', 'released')) OR "
        "(OLD.state = 'dispatched' AND NEW.state IN ('committed', 'lost')))",
        "an attempt moves reserved, dispatched, then committed or lost; or reserved, released",
    ),
    _abort("attempts_are_kept", "BEFORE DELETE ON attempts", "attempts are never deleted"),
]

EVENTS = f"""CREATE TABLE events (
  run_id TEXT NOT NULL REFERENCES runs(id),
  seq INTEGER NOT NULL CHECK (seq >= 1),
  kind TEXT NOT NULL CHECK ({_one_of("kind", EventKind)}),
  fence INTEGER NOT NULL CHECK (fence >= 0),
  attempt_key TEXT REFERENCES attempts(key),
  payload TEXT NOT NULL CHECK (json_valid(payload)),
  payload_digest TEXT NOT NULL,
  at_ms INTEGER NOT NULL,
  PRIMARY KEY (run_id, seq)
) STRICT"""

EVENT_TRIGGERS = [
    _abort(
        "events_are_contiguous",
        "BEFORE INSERT ON events WHEN NEW.seq != "
        "(SELECT COALESCE(MAX(seq), 0) + 1 FROM events WHERE run_id = NEW.run_id)",
        "event sequence numbers are contiguous",
    ),
    _abort("events_are_never_updated", "BEFORE UPDATE ON events", "events are append-only"),
    _abort("events_are_never_deleted", "BEFORE DELETE ON events", "events are append-only"),
]


CANCELLATIONS = f"""CREATE TABLE cancellations (
  run_id TEXT PRIMARY KEY REFERENCES runs(id),
  requested_ms INTEGER NOT NULL,
  fence INTEGER NOT NULL CHECK (fence >= 0),
  reason TEXT NOT NULL CHECK (length(reason) BETWEEN 1 AND {CANCEL_REASON_MAX})
) STRICT"""

CANCELLATION_TRIGGERS = [
    _abort(
        "cancellations_of_open_runs_only",
        "BEFORE INSERT ON cancellations WHEN "
        "(SELECT phase FROM runs WHERE id = NEW.run_id) = 'closed'",
        "a closed run cannot be cancelled",
    ),
    _abort(
        "cancellations_are_never_updated",
        "BEFORE UPDATE ON cancellations",
        "a cancellation request is never changed",
    ),
    _abort(
        "cancellations_are_never_deleted",
        "BEFORE DELETE ON cancellations",
        "a cancellation request is never deleted",
    ),
]

_STORED_CODES = [code for code in IntakeCode if code not in UNSTORED]

DELIVERIES = f"""CREATE TABLE deliveries (
  installation INTEGER NOT NULL CHECK (installation >= 1),
  delivery_id TEXT NOT NULL CHECK (length(delivery_id) = 36),
  received_ms INTEGER NOT NULL CHECK (received_ms >= 0),
  event TEXT NOT NULL CHECK (length(event) BETWEEN 1 AND 64),
  body_sha256 TEXT NOT NULL CHECK (length(body_sha256) = 64),
  code TEXT NOT NULL CHECK ({_one_of("code", _STORED_CODES)}),
  reason TEXT NOT NULL CHECK (length(reason) BETWEEN 1 AND {DELIVERY_REASON_MAX}),
  repository_id INTEGER CHECK (repository_id IS NULL OR repository_id >= 1),
  sha TEXT CHECK (sha IS NULL OR length(sha) = 40),
  workflow_run_id INTEGER CHECK (workflow_run_id IS NULL OR workflow_run_id >= 1),
  run_attempt INTEGER CHECK (run_attempt IS NULL OR run_attempt >= 1),
  PRIMARY KEY (installation, delivery_id),
  CHECK (code <> 'recorded' OR (repository_id IS NOT NULL AND sha IS NOT NULL
    AND workflow_run_id IS NOT NULL AND run_attempt IS NOT NULL))
) STRICT"""

DELIVERY_RULES = [
    "CREATE UNIQUE INDEX one_recording_per_run_attempt"
    " ON deliveries (repository_id, workflow_run_id, run_attempt) WHERE code = 'recorded'",
    _abort(
        "deliveries_are_never_updated",
        "BEFORE UPDATE ON deliveries",
        "delivery answers are never changed",
    ),
    _abort(
        "deliveries_are_never_deleted",
        "BEFORE DELETE ON deliveries",
        "delivery answers are never deleted",
    ),
]

FETCHES = f"""CREATE TABLE fetches (
  installation INTEGER NOT NULL,
  delivery_id TEXT NOT NULL,
  fetched_ms INTEGER NOT NULL CHECK (fetched_ms >= 0),
  code TEXT NOT NULL CHECK ({_one_of("code", list(FetchCode))}),
  reason TEXT NOT NULL CHECK (length(reason) BETWEEN 1 AND {DELIVERY_REASON_MAX}),
  status INTEGER CHECK (status IS NULL OR status BETWEEN 100 AND 599),
  stream_sha256 TEXT CHECK (stream_sha256 IS NULL OR length(stream_sha256) = 64),
  incident_digest TEXT CHECK (incident_digest IS NULL OR length(incident_digest) = 64),
  PRIMARY KEY (installation, delivery_id),
  FOREIGN KEY (installation, delivery_id) REFERENCES deliveries (installation, delivery_id),
  CHECK ((incident_digest IS NOT NULL) = (code = 'captured'))
) STRICT"""

FETCH_RULES = [
    _abort("fetches_are_never_updated", "BEFORE UPDATE ON fetches", "fetches are never changed"),
    _abort("fetches_are_never_deleted", "BEFORE DELETE ON fetches", "fetches are never deleted"),
]

APPROVALS = f"""CREATE TABLE approvals (
  sequence INTEGER PRIMARY KEY,
  check_digest TEXT NOT NULL CHECK (length(check_digest) = 64),
  repository TEXT NOT NULL CHECK (length(repository) BETWEEN 3 AND 140),
  sha TEXT NOT NULL CHECK (length(sha) = 40),
  approver TEXT NOT NULL CHECK (length(approver) BETWEEN 1 AND {APPROVER_MAX}),
  approved_ms INTEGER NOT NULL CHECK (approved_ms >= 0),
  expires_ms INTEGER NOT NULL,
  CHECK (expires_ms > approved_ms AND expires_ms <= approved_ms + {MAX_APPROVAL_MS})
) STRICT"""

PUBLICATIONS = f"""CREATE TABLE publications (
  check_digest TEXT PRIMARY KEY CHECK (length(check_digest) = 64),
  repository TEXT NOT NULL,
  repository_id INTEGER NOT NULL CHECK (repository_id >= 1),
  sha TEXT NOT NULL CHECK (length(sha) = 40),
  state TEXT NOT NULL CHECK ({_one_of("state", list(PublicationState))}),
  dispatched_ms INTEGER NOT NULL CHECK (dispatched_ms >= 0),
  approval INTEGER REFERENCES approvals (sequence),
  check_run_id INTEGER CHECK (check_run_id IS NULL OR check_run_id >= 1),
  html_url TEXT,
  published_ms INTEGER,
  CHECK ((state = 'published') = (approval IS NOT NULL AND check_run_id IS NOT NULL
    AND published_ms IS NOT NULL)),
  CHECK (html_url IS NULL OR state = 'published')
) STRICT"""

PUBLICATION_RULES = [
    _abort(
        "approvals_are_never_updated", "BEFORE UPDATE ON approvals", "approvals are never changed"
    ),
    _abort(
        "approvals_are_never_deleted", "BEFORE DELETE ON approvals", "approvals are never deleted"
    ),
    _abort(
        "publications_are_never_deleted",
        "BEFORE DELETE ON publications",
        "publications are never deleted",
    ),
    _abort(
        "publications_only_become_published",
        "BEFORE UPDATE ON publications WHEN NOT (OLD.state = 'dispatched'"
        " AND NEW.state = 'published' AND NEW.check_digest IS OLD.check_digest"
        " AND NEW.repository IS OLD.repository AND NEW.repository_id IS OLD.repository_id"
        " AND NEW.sha IS OLD.sha AND NEW.dispatched_ms IS OLD.dispatched_ms)",
        "a publication only moves from dispatched to published",
    ),
]

SNAPSHOTS = f"""CREATE TABLE snapshots (
  sequence INTEGER PRIMARY KEY,
  repository_id INTEGER NOT NULL CHECK (repository_id >= 1),
  sha TEXT NOT NULL CHECK (length(sha) = 40),
  installation INTEGER NOT NULL CHECK (installation >= 1),
  attempted_ms INTEGER NOT NULL CHECK (attempted_ms >= 0),
  code TEXT NOT NULL CHECK ({_one_of("code", list(SnapshotCode))}),
  reason TEXT NOT NULL CHECK (length(reason) BETWEEN 1 AND {DELIVERY_REASON_MAX}),
  status INTEGER CHECK (status IS NULL OR status BETWEEN 100 AND 599),
  tree_sha256 TEXT CHECK (tree_sha256 IS NULL OR length(tree_sha256) = 64),
  files INTEGER CHECK (files IS NULL OR files >= 0),
  CHECK ((tree_sha256 IS NOT NULL) = (code = 'snapshotted')),
  CHECK ((files IS NOT NULL) = (code = 'snapshotted')),
  CHECK ((status IS NOT NULL) = (code = 'refused'))
) STRICT"""

SNAPSHOT_RULES = [
    _abort(
        "snapshots_are_never_updated", "BEFORE UPDATE ON snapshots", "snapshots are never changed"
    ),
    _abort(
        "snapshots_are_never_deleted", "BEFORE DELETE ON snapshots", "snapshots are never deleted"
    ),
    _abort(
        "only_a_refusal_is_tried_again",
        "BEFORE INSERT ON snapshots WHEN EXISTS (SELECT 1 FROM snapshots"
        " WHERE repository_id = NEW.repository_id AND sha = NEW.sha AND code <> 'refused')",
        "a commit is settled once an attempt to snapshot it is not a refusal",
    ),
]

ADDED: dict[int, list[str]] = {
    2: [CANCELLATIONS, *CANCELLATION_TRIGGERS],
    3: [DELIVERIES, *DELIVERY_RULES],
    4: [FETCHES, *FETCH_RULES],
    5: [APPROVALS, PUBLICATIONS, *PUBLICATION_RULES],
    6: [SNAPSHOTS, *SNAPSHOT_RULES],
}
"""What each version after the first adds to the one before it. Nothing is ever rebuilt."""


def statements(version: int = SCHEMA_VERSION) -> list[str]:
    """Every statement that creates an empty ledger at ``version``, in order."""
    if not 1 <= version <= SCHEMA_VERSION:
        raise ValueError(f"no ledger schema {version}")
    first = [_runs(), *_run_triggers(), ATTEMPTS, *ATTEMPT_TRIGGERS, EVENTS, *EVENT_TRIGGERS]
    return first + upgrade(1, to=version)


def upgrade(version: int, *, to: int = SCHEMA_VERSION) -> list[str]:
    """The statements that bring a ledger at ``version`` to ``to``: additions only."""
    return [statement for added in range(version + 1, to + 1) for statement in ADDED[added]]
