"""Leases, fencing tokens and the run lifecycle."""

import sqlite3
from pathlib import Path

import pytest

from orderwitness.ledger.errors import (
    LeaseHeldError,
    PhaseError,
    RunClosedError,
    StaleLeaseError,
)
from orderwitness.ledger.records import EventKind, RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from tests.unit.ledger.helpers import START_MS, FakeClock, admission

TTL = 30_000


def test_a_claim_takes_the_next_fence_and_is_logged(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    assert (lease.fence, lease.until_ms) == (1, START_MS + TTL)
    state = ledger.run(run.run_id)
    assert (state.fence, state.lease_owner, state.lease_until_ms) == (1, "worker-a", lease.until_ms)
    claimed = ledger.events(run.run_id)[-1]
    assert claimed.kind is EventKind.LEASE_CLAIMED
    assert claimed.fence == 1
    assert claimed.data() == {
        "worker": "worker-a",
        "until_ms": lease.until_ms,
        "previous_owner": None,
    }


def test_another_worker_cannot_claim_a_live_lease(ledger: Ledger, clock: FakeClock) -> None:
    run = ledger.admit(admission())
    ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    clock.advance(TTL - 1)
    with pytest.raises(LeaseHeldError, match="worker-a holds"):
        ledger.claim(run.run_id, "worker-b", ttl_ms=TTL)


def test_an_expired_lease_can_be_taken_and_its_holder_is_fenced_out(
    ledger: Ledger, clock: FakeClock
) -> None:
    run = ledger.admit(admission())
    old = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    clock.advance(TTL)
    new = ledger.claim(run.run_id, "worker-b", ttl_ms=TTL)
    assert new.fence == old.fence + 1
    with pytest.raises(StaleLeaseError, match="superseded by fence 2 of worker-b"):
        ledger.advance(old, RunPhase.PREPARING)
    assert ledger.run(run.run_id).phase is RunPhase.QUEUED


def test_an_expired_lease_cannot_write_even_if_nobody_took_it(
    ledger: Ledger, clock: FakeClock
) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    clock.advance(TTL)
    with pytest.raises(StaleLeaseError, match="expired"):
        ledger.advance(lease, RunPhase.PREPARING)
    with pytest.raises(StaleLeaseError):
        ledger.renew(lease, ttl_ms=TTL)


def test_a_restarted_worker_gets_a_new_fence_and_its_old_self_is_stale(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    before = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    after = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    assert after.fence == before.fence + 1
    with pytest.raises(StaleLeaseError):
        ledger.advance(before, RunPhase.PREPARING)
    ledger.advance(after, RunPhase.PREPARING)


def test_renewal_extends_the_lease_without_a_new_fence_or_event(
    ledger: Ledger, clock: FakeClock
) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    events = len(ledger.events(run.run_id))
    clock.advance(TTL - 1)
    renewed = ledger.renew(lease, ttl_ms=TTL)
    assert (renewed.fence, renewed.until_ms) == (lease.fence, clock.now + TTL)
    clock.advance(TTL - 1)
    ledger.advance(renewed, RunPhase.PREPARING)
    assert len(ledger.events(run.run_id)) == events + 1


@pytest.mark.parametrize("ttl", [0, -1])
def test_a_lease_needs_a_positive_time_to_live(ledger: Ledger, ttl: int) -> None:
    run = ledger.admit(admission())
    with pytest.raises(ValueError, match="positive"):
        ledger.claim(run.run_id, "worker-a", ttl_ms=ttl)


def test_the_lifecycle_is_followed_and_logged(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    for phase in (RunPhase.PREPARING, RunPhase.EXPLORING, RunPhase.VERIFYING, RunPhase.REVIEW):
        assert ledger.advance(lease, phase).phase is phase
    closed = ledger.conclude(lease, Verdict.MECHANISM_SUPPORTED, reason="verifier signed")
    assert (closed.phase, closed.verdict) == (RunPhase.CLOSED, Verdict.MECHANISM_SUPPORTED)
    assert closed.lease_owner is None
    kinds = [e.kind for e in ledger.events(run.run_id)]
    assert kinds == [
        EventKind.ADMITTED,
        EventKind.LEASE_CLAIMED,
        *[EventKind.PHASE_CHANGED] * 4,
        EventKind.CLOSED,
    ]
    assert [e.seq for e in ledger.events(run.run_id)] == list(range(1, 8))


@pytest.mark.parametrize(
    ("path", "target"),
    [
        ((), RunPhase.EXPLORING),
        ((RunPhase.PREPARING,), RunPhase.REVIEW),
        ((RunPhase.PREPARING, RunPhase.INCONCLUSIVE), RunPhase.EXPLORING),
    ],
)
def test_a_phase_cannot_be_skipped_or_reversed(
    ledger: Ledger, path: tuple[RunPhase, ...], target: RunPhase
) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    for phase in path:
        ledger.advance(lease, phase)
    with pytest.raises(PhaseError, match="cannot go"):
        ledger.advance(lease, target)


def test_an_evidence_verdict_closes_only_the_phase_that_reached_it(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.advance(lease, RunPhase.PREPARING)
    with pytest.raises(PhaseError, match="cannot close as mechanism_supported"):
        ledger.conclude(lease, Verdict.MECHANISM_SUPPORTED, reason="no evidence yet")
    ledger.advance(lease, RunPhase.INCONCLUSIVE)
    with pytest.raises(PhaseError):
        ledger.conclude(lease, Verdict.ORDER_WITNESS_ONLY, reason="not verified")
    assert ledger.conclude(lease, Verdict.UNSUPPORTED, reason="no adapter").verdict is (
        Verdict.UNSUPPORTED
    )


@pytest.mark.parametrize("verdict", [Verdict.CANCELLED, Verdict.STALE, Verdict.POLICY_DENIED])
def test_cancellation_staleness_and_denial_close_any_open_phase(
    ledger: Ledger, verdict: Verdict
) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    assert ledger.conclude(lease, verdict, reason="owner asked").verdict is verdict


def test_a_closed_run_refuses_every_write(ledger: Ledger, ledger_path: Path) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.conclude(lease, Verdict.CANCELLED, reason="owner asked")
    with pytest.raises(RunClosedError):
        ledger.claim(run.run_id, "worker-b", ttl_ms=TTL)
    with pytest.raises(RunClosedError):
        ledger.advance(lease, RunPhase.PREPARING)
    db = sqlite3.connect(ledger_path, isolation_level=None)
    with pytest.raises(sqlite3.IntegrityError, match="closed run is final"):
        db.execute("UPDATE runs SET phase = 'queued', verdict = NULL WHERE id = ?", (run.run_id,))


def test_the_database_refuses_to_lower_a_fence(ledger: Ledger, ledger_path: Path) -> None:
    run = ledger.admit(admission())
    ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    db = sqlite3.connect(ledger_path, isolation_level=None)
    with pytest.raises(sqlite3.IntegrityError, match="fence never decreases"):
        db.execute("UPDATE runs SET fence = 0 WHERE id = ?", (run.run_id,))
