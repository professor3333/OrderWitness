"""Shared builders for the ledger tests."""

import sqlite3

from orderwitness.ledger.budget import Budget, Charge
from orderwitness.ledger.records import Admission
from orderwitness.ledger.schema import SCHEMA_VERSION

START_MS = 1_800_000_000_000

ADDED_TABLES = {
    2: ("cancellations",),
    3: ("deliveries",),
    4: ("fetches",),
    5: ("publications", "approvals"),
    6: ("snapshots",),
}
"""The tables each schema version after the first added, in an order they can be dropped in;
dropping a table takes its triggers too."""


def as_version(db: sqlite3.Connection, version: int) -> None:
    """Make a current ledger the ledger an older build made, by taking away what came later."""
    for later in range(SCHEMA_VERSION, version, -1):
        for table in ADDED_TABLES[later]:
            db.execute(f"DROP TABLE {table}")
    db.execute(f"PRAGMA user_version = {version}")


class FakeClock:
    """Wall time that moves only when a test says so."""

    def __init__(self, now: int = START_MS) -> None:
        self.now = now

    def __call__(self) -> int:
        return self.now

    def advance(self, ms: int) -> None:
        self.now += ms


SMALL = Budget(
    limits=Charge(
        decisions=2,
        executions=3,
        tool_calls=5,
        input_tokens=1_000,
        output_tokens=200,
        api_microusd=10_000,
    ),
    deadline_ms=60_000,
    verifier_reserve_ms=10_000,
)


def admission(job_key: str = "job-1", **changes: object) -> Admission:
    fields: dict[str, object] = {
        "tenant": "local",
        "job_key": job_key,
        "task_hash": "task-a",
        "source_sha": "886d7de",
        "image": "sha256:aaaa",
        "policy_hash": "policy-1",
        "budget": SMALL,
    }
    fields.update(changes)
    return Admission.model_validate(fields)
