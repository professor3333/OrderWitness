"""Random reservations, settlements, crashes and stale writers never break the books."""

import tempfile
from pathlib import Path

import pytest
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from orderwitness.ledger.budget import ZERO, Budget, Charge
from orderwitness.ledger.errors import BudgetExceededError, StaleLeaseError
from orderwitness.ledger.records import (
    OPEN_ATTEMPT_STATES,
    Attempt,
    AttemptKind,
    AttemptState,
    Lease,
    RunPhase,
)
from orderwitness.ledger.resume import Binding, FoundReceipt, resume
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import FakeClock, admission

TTL = 1_000
BUDGET = Budget(
    limits=Charge(
        decisions=4,
        executions=6,
        tool_calls=9,
        input_tokens=2_000,
        output_tokens=400,
        api_microusd=20_000,
    ),
    deadline_ms=10**9,
    verifier_reserve_ms=1,
)
BINDING = Binding(source_sha="886d7de", image="sha256:aaaa", policy_hash="policy-1")

kinds = st.sampled_from(list(AttemptKind))
decisions = st.builds(
    lambda i, o, c: Charge.decision(input_tokens=i, max_output_tokens=o, api_microusd=c),
    st.integers(0, 900),
    st.integers(0, 200),
    st.integers(0, 9_000),
)


def total(charges: list[Charge]) -> Charge:
    result = ZERO
    for charge in charges:
        result = result + charge
    return result


class LedgerMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.directory = tempfile.TemporaryDirectory()
        self.clock = FakeClock()
        self.ledger = Ledger.open(Path(self.directory.name) / "ledger.db", clock=self.clock)
        self.run_id = self.ledger.admit(admission(budget=BUDGET)).run_id
        self.lease = self.ledger.claim(self.run_id, "worker-0", ttl_ms=TTL)
        self.ledger.advance(self.lease, RunPhase.PREPARING)
        self.stale: list[Lease] = []
        self.next_key = 0
        self.workers = 0

    def teardown(self) -> None:
        self.ledger.close()
        self.directory.cleanup()

    def keys(self, state: AttemptState, *, own_fence: bool = False) -> list[str]:
        return [
            a.key
            for a in self.ledger.attempts(self.run_id, frozenset({state}))
            if not own_fence or a.fence == self.lease.fence
        ]

    @rule(kind=kinds, decision=decisions)
    def reserve(self, kind: AttemptKind, decision: Charge) -> None:
        worst = {
            AttemptKind.PROBE: Charge.probe(),
            AttemptKind.READ: Charge.read(),
            AttemptKind.DECISION: decision,
        }[kind]
        remaining = self.ledger.run(self.run_id).remaining
        self.next_key += 1
        key = f"k{self.next_key}"
        if remaining.covers(worst):
            attempt = self.ledger.reserve(
                self.lease, key=key, kind=kind, action_digest=key, worst=worst
            )
            assert attempt.state is AttemptState.RESERVED
        else:
            with pytest.raises(BudgetExceededError):
                self.ledger.reserve(self.lease, key=key, kind=kind, action_digest=key, worst=worst)

    @precondition(lambda self: bool(self.keys(AttemptState.RESERVED, own_fence=True)))
    @rule(data=st.data())
    def dispatch(self, data: st.DataObject) -> None:
        key = data.draw(st.sampled_from(self.keys(AttemptState.RESERVED, own_fence=True)))
        self.ledger.dispatch(self.lease, key)

    @precondition(lambda self: bool(self.keys(AttemptState.DISPATCHED)))
    @rule(data=st.data(), share=st.floats(0, 1))
    def commit(self, data: st.DataObject, share: float) -> None:
        key = data.draw(st.sampled_from(self.keys(AttemptState.DISPATCHED)))
        worst = self.ledger.attempt(key).worst
        actual = Charge.of([int(amount * share) for amount in worst.amounts()])
        self.ledger.commit(self.lease, key, actual=actual, receipt_digest=f"receipt-{key}")

    @precondition(lambda self: bool(self.keys(AttemptState.RESERVED)))
    @rule(data=st.data())
    def release(self, data: st.DataObject) -> None:
        key = data.draw(st.sampled_from(self.keys(AttemptState.RESERVED)))
        self.ledger.release(self.lease, key)

    @precondition(lambda self: bool(self.keys(AttemptState.DISPATCHED)))
    @rule(data=st.data())
    def lose(self, data: st.DataObject) -> None:
        key = data.draw(st.sampled_from(self.keys(AttemptState.DISPATCHED)))
        self.ledger.lose(self.lease, key)

    @rule(found=st.sets(st.integers(1, 40)))
    def crash_and_resume(self, found: set[int]) -> None:
        """The worker dies; after its lease expires another takes over and reconciles."""
        before = self.ledger.run(self.run_id)
        self.stale.append(self.lease)
        self.clock.advance(TTL)
        self.workers += 1

        def lookup(attempt: Attempt) -> FoundReceipt | None:
            if int(attempt.key[1:]) not in found:
                return None
            return FoundReceipt(digest=f"receipt-{attempt.key}", actual=attempt.worst)

        report = resume(
            self.ledger,
            self.run_id,
            worker=f"worker-{self.workers}",
            binding=BINDING,
            find_receipt=lookup,
            ttl_ms=TTL,
        )
        self.lease = report.lease
        after = self.ledger.run(self.run_id)
        assert not self.ledger.attempts(self.run_id, OPEN_ATTEMPT_STATES)
        assert after.spent.covers(before.spent)
        assert (after.deadline_ms, after.limits) == (before.deadline_ms, before.limits)

    @precondition(lambda self: bool(self.stale))
    @rule(data=st.data())
    def a_stale_worker_writes(self, data: st.DataObject) -> None:
        old = data.draw(st.sampled_from(self.stale))
        before = self.ledger.run(self.run_id)
        with pytest.raises(StaleLeaseError):
            self.ledger.reserve(
                old, key="stale", kind=AttemptKind.READ, action_digest="s", worst=Charge.read()
            )
        assert self.ledger.run(self.run_id) == before

    @invariant()
    def never_more_than_the_limits(self) -> None:
        state = self.ledger.run(self.run_id)
        assert state.limits.covers(state.spent + state.reserved)

    @invariant()
    def reservations_are_exactly_the_open_worst_cases(self) -> None:
        attempts = self.ledger.attempts(self.run_id)
        state = self.ledger.run(self.run_id)
        assert state.reserved == total(
            [a.worst for a in attempts if a.state in OPEN_ATTEMPT_STATES]
        )
        assert state.spent == total([a.actual for a in attempts if a.actual is not None])

    @invariant()
    def lost_attempts_cost_their_worst_case(self) -> None:
        for attempt in self.ledger.attempts(self.run_id, frozenset({AttemptState.LOST})):
            assert attempt.actual == attempt.worst

    @invariant()
    def events_are_contiguous_and_fenced_in_order(self) -> None:
        events = self.ledger.events(self.run_id)
        assert [e.seq for e in events] == list(range(1, len(events) + 1))
        fences = [e.fence for e in events]
        assert fences == sorted(fences)


LedgerMachine.TestCase.settings = settings(max_examples=60, stateful_step_count=40, deadline=None)
TestLedgerProperties = LedgerMachine.TestCase
