"""Reserve, dispatch, then settle: worst case first, actual cost once, nothing double-counted."""

import sqlite3
from pathlib import Path

import pytest

from orderwitness.ledger.budget import ZERO, Charge
from orderwitness.ledger.errors import (
    AttemptError,
    BudgetExceededError,
    DeadlineExceededError,
    PhaseError,
    StaleLeaseError,
)
from orderwitness.ledger.records import (
    AttemptKind,
    AttemptState,
    EventKind,
    Lease,
    RunPhase,
    RunState,
)
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from tests.unit.ledger.helpers import SMALL, FakeClock, admission

TTL = 600_000
DECISION = Charge.decision(input_tokens=400, max_output_tokens=100)


def started(ledger: Ledger, worker: str = "worker-a") -> tuple[RunState, Lease]:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, worker, ttl_ms=TTL)
    ledger.advance(lease, RunPhase.PREPARING)
    return run, lease


def probe(ledger: Ledger, lease: Lease, key: str = "k1") -> str:
    ledger.reserve(
        lease, key=key, kind=AttemptKind.PROBE, action_digest=f"a-{key}", worst=Charge.probe()
    )
    return key


def test_a_reservation_holds_the_worst_case_and_is_logged(ledger: Ledger) -> None:
    run, lease = started(ledger)
    attempt = ledger.reserve(
        lease, key="k1", kind=AttemptKind.DECISION, action_digest="a1", worst=DECISION
    )
    assert (attempt.state, attempt.fence, attempt.actual) == (AttemptState.RESERVED, 1, None)
    state = ledger.run(run.run_id)
    assert state.reserved == DECISION
    assert state.spent == ZERO
    assert state.remaining == SMALL.limits - DECISION
    event = ledger.events(run.run_id)[-1]
    assert (event.kind, event.attempt_key) == (EventKind.RESERVED, "k1")
    assert event.data()["worst"] == DECISION.model_dump()


def test_nothing_is_reserved_before_preparing(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    with pytest.raises(PhaseError, match="queued"):
        probe(ledger, lease)


def test_a_worst_case_that_does_not_fit_is_refused_and_changes_nothing(ledger: Ledger) -> None:
    run, lease = started(ledger)
    before = (ledger.run(run.run_id), ledger.events(run.run_id))
    too_big = Charge.decision(input_tokens=SMALL.limits.input_tokens + 1, max_output_tokens=500)
    with pytest.raises(BudgetExceededError) as refused:
        ledger.reserve(lease, key="k1", kind=AttemptKind.DECISION, action_digest="a", worst=too_big)
    assert refused.value.dimensions == ("input_tokens", "output_tokens")
    assert (ledger.run(run.run_id), ledger.events(run.run_id)) == before
    assert ledger.attempts(run.run_id) == ()


def test_reservations_count_against_the_budget_before_anything_is_spent(ledger: Ledger) -> None:
    _, lease = started(ledger)
    for n in range(SMALL.limits.executions):
        probe(ledger, lease, f"k{n}")
    with pytest.raises(BudgetExceededError, match="executions"):
        probe(ledger, lease, "one-more")


def test_nothing_new_is_reserved_inside_the_verifiers_reserve(
    ledger: Ledger, clock: FakeClock
) -> None:
    run, lease = started(ledger)
    clock.now = ledger.run(run.run_id).search_deadline_ms
    with pytest.raises(DeadlineExceededError, match="verifier's reserve"):
        probe(ledger, lease)


def test_reserving_the_same_action_again_returns_the_same_attempt(ledger: Ledger) -> None:
    run, lease = started(ledger)
    first = ledger.reserve(
        lease, key="k1", kind=AttemptKind.PROBE, action_digest="a1", worst=Charge.probe()
    )
    events = len(ledger.events(run.run_id))
    again = ledger.reserve(
        lease, key="k1", kind=AttemptKind.PROBE, action_digest="a1", worst=Charge.probe()
    )
    assert again == first
    assert ledger.run(run.run_id).reserved == Charge.probe()
    assert len(ledger.events(run.run_id)) == events


def test_a_dispatch_key_cannot_name_another_action(ledger: Ledger) -> None:
    _, lease = started(ledger)
    probe(ledger, lease, "k1")
    with pytest.raises(AttemptError, match="another action"):
        ledger.reserve(
            lease, key="k1", kind=AttemptKind.PROBE, action_digest="other", worst=Charge.probe()
        )


@pytest.mark.parametrize(
    ("kind", "worst"),
    [
        (AttemptKind.PROBE, Charge.read()),
        (AttemptKind.READ, Charge.probe()),
        (AttemptKind.DECISION, Charge.probe()),
        (AttemptKind.PROBE, Charge(executions=2, tool_calls=2)),
    ],
)
def test_a_worst_case_must_be_the_cost_of_one_action_of_its_kind(
    ledger: Ledger, kind: AttemptKind, worst: Charge
) -> None:
    _, lease = started(ledger)
    with pytest.raises(AttemptError, match=f"one {kind.value}"):
        ledger.reserve(lease, key="k1", kind=kind, action_digest="a", worst=worst)


def test_commit_spends_the_actual_cost_and_returns_the_rest(ledger: Ledger) -> None:
    run, lease = started(ledger)
    ledger.reserve(lease, key="k1", kind=AttemptKind.DECISION, action_digest="a1", worst=DECISION)
    ledger.dispatch(lease, "k1")
    actual = Charge.decision(input_tokens=400, max_output_tokens=37)
    committed = ledger.commit(lease, "k1", actual=actual, receipt_digest="r1")
    assert (committed.state, committed.actual, committed.receipt_digest) == (
        AttemptState.COMMITTED,
        actual,
        "r1",
    )
    state = ledger.run(run.run_id)
    assert (state.spent, state.reserved) == (actual, ZERO)
    kinds = [e.kind for e in ledger.events(run.run_id)][-3:]
    assert kinds == [EventKind.RESERVED, EventKind.DISPATCHED, EventKind.COMMITTED]


def test_an_attempt_moves_only_forward(ledger: Ledger) -> None:
    _, lease = started(ledger)
    key = probe(ledger, lease)
    with pytest.raises(AttemptError, match="is reserved, not dispatched"):
        ledger.commit(lease, key, actual=Charge.probe(), receipt_digest="r1")
    ledger.dispatch(lease, key)
    with pytest.raises(AttemptError, match="is dispatched, not reserved"):
        ledger.dispatch(lease, key)
    with pytest.raises(AttemptError, match="not reserved"):
        ledger.release(lease, key)
    ledger.commit(lease, key, actual=Charge.probe(), receipt_digest="r1")
    with pytest.raises(AttemptError, match="is committed"):
        ledger.lose(lease, key)


def test_an_action_cannot_cost_more_than_it_reserved(ledger: Ledger) -> None:
    _, lease = started(ledger)
    ledger.reserve(lease, key="k1", kind=AttemptKind.DECISION, action_digest="a1", worst=DECISION)
    ledger.dispatch(lease, "k1")
    with pytest.raises(AttemptError, match="output_tokens"):
        ledger.commit(
            lease,
            "k1",
            actual=Charge.decision(input_tokens=400, max_output_tokens=101),
            receipt_digest="r1",
        )


def test_a_receipt_is_recorded_once(ledger: Ledger) -> None:
    _, lease = started(ledger)
    for key in ("k1", "k2"):
        probe(ledger, lease, key)
        ledger.dispatch(lease, key)
    ledger.commit(lease, "k1", actual=Charge.probe(), receipt_digest="same")
    with pytest.raises(AttemptError, match="already recorded for attempt k1"):
        ledger.commit(lease, "k2", actual=Charge.probe(), receipt_digest="same")


def test_release_returns_an_undispatched_reservation(ledger: Ledger) -> None:
    run, lease = started(ledger)
    key = probe(ledger, lease)
    released = ledger.release(lease, key)
    assert (released.state, released.actual) == (AttemptState.RELEASED, None)
    state = ledger.run(run.run_id)
    assert (state.spent, state.reserved) == (ZERO, ZERO)


def test_a_lost_attempt_is_charged_its_worst_case(ledger: Ledger) -> None:
    run, lease = started(ledger)
    ledger.reserve(lease, key="k1", kind=AttemptKind.DECISION, action_digest="a1", worst=DECISION)
    ledger.dispatch(lease, "k1")
    lost = ledger.lose(lease, "k1")
    assert (lost.state, lost.actual) == (AttemptState.LOST, DECISION)
    state = ledger.run(run.run_id)
    assert (state.spent, state.reserved) == (DECISION, ZERO)
    assert ledger.events(run.run_id)[-1].kind is EventKind.LOST


def test_a_fenced_out_worker_can_neither_reserve_nor_settle(
    ledger: Ledger, clock: FakeClock
) -> None:
    run, old = started(ledger)
    key = probe(ledger, old)
    ledger.dispatch(old, key)
    clock.advance(TTL)
    new = ledger.claim(run.run_id, "worker-b", ttl_ms=TTL)
    for write in (
        lambda: probe(ledger, old, "k2"),
        lambda: ledger.commit(old, key, actual=Charge.probe(), receipt_digest="r1"),
        lambda: ledger.lose(old, key),
    ):
        with pytest.raises(StaleLeaseError):
            write()
    assert ledger.commit(new, key, actual=Charge.probe(), receipt_digest="r1").fence == old.fence


def test_an_attempt_from_an_earlier_fence_is_released_not_dispatched(ledger: Ledger) -> None:
    run, old = started(ledger)
    key = probe(ledger, old)
    new = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    with pytest.raises(AttemptError, match="release it instead"):
        ledger.dispatch(new, key)
    assert ledger.release(new, key).state is AttemptState.RELEASED


def test_a_run_closes_only_once_every_attempt_is_settled(ledger: Ledger) -> None:
    _, lease = started(ledger)
    key = probe(ledger, lease)
    with pytest.raises(AttemptError, match=f"settle these attempts first: {key}"):
        ledger.conclude(lease, Verdict.CANCELLED, reason="owner asked")
    ledger.release(lease, key)
    assert ledger.conclude(lease, Verdict.CANCELLED, reason="owner asked").verdict is (
        Verdict.CANCELLED
    )


def test_attempts_are_listed_in_reservation_order_and_filtered_by_state(ledger: Ledger) -> None:
    run, lease = started(ledger)
    for key in ("k3", "k1", "k2"):
        probe(ledger, lease, key)
    ledger.dispatch(lease, "k1")
    assert [a.key for a in ledger.attempts(run.run_id)] == ["k3", "k1", "k2"]
    dispatched = ledger.attempts(run.run_id, frozenset({AttemptState.DISPATCHED}))
    assert [a.key for a in dispatched] == ["k1"]
    with pytest.raises(AttemptError, match="no attempt"):
        ledger.attempt("missing")


def raw(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def test_the_database_keeps_settled_attempts_as_they_are(ledger: Ledger, ledger_path: Path) -> None:
    _, lease = started(ledger)
    key = probe(ledger, lease)
    ledger.dispatch(lease, key)
    ledger.commit(lease, key, actual=Charge.probe(), receipt_digest="r1")
    db = raw(ledger_path)
    with pytest.raises(sqlite3.IntegrityError, match="settled attempt is immutable"):
        db.execute("UPDATE attempts SET receipt_digest = 'forged' WHERE key = ?", (key,))
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        db.execute("DELETE FROM attempts WHERE key = ?", (key,))


def test_the_database_refuses_to_skip_dispatch(ledger: Ledger, ledger_path: Path) -> None:
    _, lease = started(ledger)
    key = probe(ledger, lease)
    with pytest.raises(sqlite3.IntegrityError, match="moves reserved, dispatched"):
        raw(ledger_path).execute(
            "UPDATE attempts SET state = 'committed', receipt_digest = 'r', actual = '{}'"
            " WHERE key = ?",
            (key,),
        )


def test_the_database_refuses_to_change_a_reserved_worst_case(
    ledger: Ledger, ledger_path: Path
) -> None:
    _, lease = started(ledger)
    key = probe(ledger, lease)
    with pytest.raises(sqlite3.IntegrityError, match="bound to its action"):
        raw(ledger_path).execute("UPDATE attempts SET worst = '{}' WHERE key = ?", (key,))
