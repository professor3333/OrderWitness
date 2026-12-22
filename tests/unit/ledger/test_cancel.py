"""Cancellation requests (ADR 0027): made without the lease, honoured at the next reservation."""

import sqlite3
from pathlib import Path

import pytest

from orderwitness.ledger import schema
from orderwitness.ledger.budget import ZERO, Charge
from orderwitness.ledger.errors import CancelledError, RunClosedError, UnknownRunError
from orderwitness.ledger.records import AttemptKind, AttemptState, EventKind, RunPhase, digest
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from tests.unit.ledger.helpers import FakeClock, admission
from tests.unit.ledger.test_store import raw

TTL = 30_000

FIRST_SCHEMA = "9aa7564da479b5194605e35e76981b27ff458ea703fbc9add601a216ff385a84"
"""Version 1, which ledgers already on disk were created with. It must never change."""


def exploring(ledger: Ledger) -> tuple[str, int]:
    """A run whose worker holds it and has started searching: its id and its worker's fence."""
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.advance(lease, RunPhase.PREPARING)
    ledger.advance(lease, RunPhase.EXPLORING)
    return run.run_id, lease.fence


def probe(ledger: Ledger, run_id: str, key: str) -> None:
    lease = ledger.claim(run_id, "worker-a", ttl_ms=TTL)
    ledger.reserve(lease, key=key, kind=AttemptKind.PROBE, action_digest=key, worst=Charge.probe())


def test_a_request_needs_no_lease_and_changes_nothing_the_lease_protects(ledger: Ledger) -> None:
    run_id, fence = exploring(ledger)
    before = ledger.run(run_id)
    request = ledger.request_cancel(run_id, reason="the owner withdrew the incident")
    assert (request.run_id, request.fence, request.reason) == (
        run_id,
        fence,
        "the owner withdrew the incident",
    )
    assert ledger.run(run_id) == before
    assert ledger.cancellation(run_id) == request


def test_asking_again_returns_the_first_request(ledger: Ledger, clock: FakeClock) -> None:
    run_id, _ = exploring(ledger)
    first = ledger.request_cancel(run_id, reason="first")
    clock.advance(1_000)
    assert ledger.request_cancel(run_id, reason="second") == first


def test_a_run_without_a_request_has_none(ledger: Ledger) -> None:
    run_id, _ = exploring(ledger)
    assert ledger.cancellation(run_id) is None


def test_an_unknown_run_refuses_a_request(ledger: Ledger) -> None:
    with pytest.raises(UnknownRunError):
        ledger.request_cancel("r0000", reason="no such run")
    with pytest.raises(UnknownRunError):
        ledger.cancellation("r0000")


def test_a_closed_run_refuses_a_request(ledger: Ledger) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.advance(lease, RunPhase.PREPARING)
    ledger.advance(lease, RunPhase.INCONCLUSIVE)
    ledger.conclude(lease, Verdict.INCONCLUSIVE, reason="not reproducible")
    with pytest.raises(RunClosedError, match="closed as inconclusive"):
        ledger.request_cancel(run.run_id, reason="too late")


@pytest.mark.parametrize("reason", ["", "x" * 501])
def test_a_request_gives_a_bounded_reason(ledger: Ledger, reason: str) -> None:
    run_id, _ = exploring(ledger)
    with pytest.raises(ValueError, match="reason"):
        ledger.request_cancel(run_id, reason=reason)
    assert ledger.cancellation(run_id) is None


def test_once_requested_the_run_reserves_nothing_more(ledger: Ledger) -> None:
    run_id, _ = exploring(ledger)
    probe(ledger, run_id, "probe-0")
    ledger.request_cancel(run_id, reason="stop")
    with pytest.raises(CancelledError, match="cancellation requested at") as refused:
        probe(ledger, run_id, "probe-1")
    assert refused.value.code == "CANCELLED"
    assert [attempt.key for attempt in ledger.attempts(run_id)] == ["probe-0"]
    assert ledger.run(run_id).reserved == Charge.probe()


def test_a_step_reserved_before_the_request_still_runs_and_is_recorded(ledger: Ledger) -> None:
    run_id, _ = exploring(ledger)
    lease = ledger.claim(run_id, "worker-a", ttl_ms=TTL)
    ledger.reserve(
        lease, key="probe-0", kind=AttemptKind.PROBE, action_digest="p", worst=Charge.probe()
    )
    ledger.request_cancel(run_id, reason="stop")
    ledger.dispatch(lease, "probe-0")
    ledger.commit(lease, "probe-0", actual=Charge.probe(), receipt_digest="receipt-0")
    assert ledger.attempt("probe-0").state is AttemptState.COMMITTED
    assert ledger.run(run_id).spent == Charge.probe()


def test_a_resumed_worker_is_refused_too(ledger: Ledger, clock: FakeClock) -> None:
    run_id, _ = exploring(ledger)
    ledger.request_cancel(run_id, reason="stop")
    clock.advance(TTL)
    lease = ledger.claim(run_id, "worker-b", ttl_ms=TTL)
    with pytest.raises(CancelledError):
        ledger.reserve(
            lease, key="probe-0", kind=AttemptKind.PROBE, action_digest="p", worst=Charge.probe()
        )


def test_the_run_closes_as_cancelled_and_its_closing_event_names_the_request(
    ledger: Ledger,
) -> None:
    run_id, _ = exploring(ledger)
    request = ledger.request_cancel(run_id, reason="the owner withdrew the incident")
    lease = ledger.claim(run_id, "worker-a", ttl_ms=TTL)
    state = ledger.conclude(lease, Verdict.CANCELLED, reason=request.closing_reason())
    assert (state.phase, state.verdict, state.reserved) == (
        RunPhase.CLOSED,
        Verdict.CANCELLED,
        ZERO,
    )
    closing = ledger.events(run_id)[-1]
    assert closing.kind is EventKind.CLOSED
    assert closing.data()["reason"] == (
        f"cancellation requested at {request.requested_ms}: the owner withdrew the incident"
    )
    assert ledger.request_cancel(run_id, reason="again") == request


# The database's own refusals, reached by bypassing the Python layer.


def test_the_database_keeps_requests_as_they_were_made(ledger: Ledger, ledger_path: Path) -> None:
    run_id, _ = exploring(ledger)
    ledger.request_cancel(run_id, reason="stop")
    db = raw(ledger_path)
    with pytest.raises(sqlite3.IntegrityError, match="never changed"):
        db.execute("UPDATE cancellations SET reason = 'other' WHERE run_id = ?", (run_id,))
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        db.execute("DELETE FROM cancellations WHERE run_id = ?", (run_id,))
    with pytest.raises(sqlite3.IntegrityError, match=r"UNIQUE|PRIMARY"):
        db.execute(
            "INSERT INTO cancellations (run_id, requested_ms, fence, reason) VALUES (?, 0, 0, 'x')",
            (run_id,),
        )


def test_the_database_refuses_a_request_on_a_closed_run(ledger: Ledger, ledger_path: Path) -> None:
    run = ledger.admit(admission())
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.conclude(lease, Verdict.CANCELLED, reason="closed before any request")
    with pytest.raises(sqlite3.IntegrityError, match="closed run cannot be cancelled"):
        raw(ledger_path).execute(
            "INSERT INTO cancellations (run_id, requested_ms, fence, reason) VALUES (?, 0, 0, 'x')",
            (run.run_id,),
        )


# Ledgers made before requests existed.


def test_the_first_schema_never_changes() -> None:
    assert digest("\n".join(schema.statements(1))) == FIRST_SCHEMA


def test_a_version_1_ledger_opens_keeps_everything_and_can_take_a_request(
    ledger_path: Path, clock: FakeClock
) -> None:
    with Ledger.open(ledger_path, clock=clock) as ledger:
        run_id, _ = exploring(ledger)
        probe(ledger, run_id, "probe-0")
        before = (ledger.run(run_id), ledger.attempts(run_id), ledger.events(run_id))
    db = raw(ledger_path)
    db.execute("DROP TABLE cancellations")
    db.execute("PRAGMA user_version = 1")
    tables = "SELECT type, name, sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY name"
    as_made = sorted(db.execute(tables).fetchall())
    fresh = sqlite3.connect(":memory:")
    for statement in schema.statements(1):
        fresh.execute(statement)
    assert as_made == sorted(fresh.execute(tables).fetchall())
    db.close()

    with Ledger.open(ledger_path, clock=clock) as ledger:
        assert (ledger.run(run_id), ledger.attempts(run_id), ledger.events(run_id)) == before
        assert ledger.request_cancel(run_id, reason="stop").run_id == run_id
    assert raw(ledger_path).execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION


def test_schema_statements_exist_only_for_known_versions() -> None:
    with pytest.raises(ValueError, match="no ledger schema 0"):
        schema.statements(0)
    with pytest.raises(ValueError, match="no ledger schema 3"):
        schema.statements(schema.SCHEMA_VERSION + 1)
