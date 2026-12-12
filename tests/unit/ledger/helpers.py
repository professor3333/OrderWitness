"""Shared builders for the ledger tests."""

from orderwitness.ledger.budget import Budget, Charge
from orderwitness.ledger.records import Admission

START_MS = 1_800_000_000_000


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
