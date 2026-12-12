"""Fault injection: a worker process dies abruptly, and the next one resumes from the file alone."""

import subprocess
import sys
from pathlib import Path

import pytest

from orderwitness.ledger.budget import ZERO, Charge
from orderwitness.ledger.records import AttemptState, EventKind, RunPhase
from orderwitness.ledger.resume import Binding, resume
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import SMALL, admission

WORKER = """
import os, sys
from pathlib import Path
from orderwitness.ledger.budget import Charge
from orderwitness.ledger.records import AttemptKind
from orderwitness.ledger.store import Ledger

path, run_id, stop = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
ledger = Ledger.open(path)
lease = ledger.claim(run_id, "worker-a", ttl_ms=600_000)
if stop == "mid-transaction":
    move = Ledger._move
    def move_then_die(self, *args, **kwargs):
        move(self, *args, **kwargs)
        os._exit(9)
    Ledger._move = move_then_die
ledger.reserve(lease, key="k1", kind=AttemptKind.PROBE, action_digest="a1", worst=Charge.probe())
if stop == "after-dispatch":
    ledger.dispatch(lease, "k1")
os._exit(9)
"""

BINDING = Binding(source_sha="886d7de", image="sha256:aaaa", policy_hash="policy-1")


def prepared(path: Path) -> str:
    with Ledger.open(path) as ledger:
        run = ledger.admit(admission())
        lease = ledger.claim(run.run_id, "worker-a", ttl_ms=600_000)
        ledger.advance(lease, RunPhase.PREPARING)
        return run.run_id


def kill_worker(path: Path, run_id: str, stop: str) -> None:
    died = subprocess.run(
        [sys.executable, "-c", WORKER, str(path), run_id, stop],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert died.returncode == 9, died.stderr


def ledgers(ledger: Ledger, run_id: str) -> dict[str, list[str]]:
    """The three views a fault-injection check inspects: reserved, dispatched, settled."""
    return {
        state.value: [a.key for a in ledger.attempts(run_id, frozenset({state}))]
        for state in AttemptState
    }


def test_a_worker_killed_after_reserving_leaves_a_reservation_that_is_returned(
    ledger_path: Path,
) -> None:
    run_id = prepared(ledger_path)
    kill_worker(ledger_path, run_id, "after-reserve")
    with Ledger.open(ledger_path) as ledger:
        assert ledgers(ledger, run_id)["reserved"] == ["k1"]
        assert ledger.run(run_id).reserved == Charge.probe()
        report = resume(
            ledger,
            run_id,
            worker="worker-a",
            binding=BINDING,
            find_receipt=lambda attempt: None,
            ttl_ms=600_000,
        )
        assert report.released == ("k1",)
        state = ledger.run(run_id)
        assert (state.spent, state.reserved) == (ZERO, ZERO)


def test_a_worker_killed_after_dispatching_has_spent_the_worst_case(ledger_path: Path) -> None:
    run_id = prepared(ledger_path)
    kill_worker(ledger_path, run_id, "after-dispatch")
    with Ledger.open(ledger_path) as ledger:
        assert ledgers(ledger, run_id)["dispatched"] == ["k1"]
        report = resume(
            ledger,
            run_id,
            worker="worker-a",
            binding=BINDING,
            find_receipt=lambda attempt: None,
            ttl_ms=600_000,
        )
        assert report.lost == ("k1",)
        state = ledger.run(run_id)
        assert (state.spent, state.reserved) == (Charge.probe(), ZERO)
        assert state.remaining.executions == SMALL.limits.executions - 1


def test_a_worker_killed_inside_a_transaction_leaves_no_trace(ledger_path: Path) -> None:
    run_id = prepared(ledger_path)
    with Ledger.open(ledger_path) as ledger:
        before = len(ledger.events(run_id))
    kill_worker(ledger_path, run_id, "mid-transaction")
    with Ledger.open(ledger_path) as ledger:
        assert ledger.attempts(run_id) == ()
        assert ledger.run(run_id).reserved == ZERO
        events = ledger.events(run_id)
        assert len(events) == before + 1
        assert events[-1].kind is EventKind.LEASE_CLAIMED


@pytest.mark.parametrize("stop", ["after-reserve", "after-dispatch"])
def test_the_killed_worker_lease_is_fenced_out_after_resume(ledger_path: Path, stop: str) -> None:
    run_id = prepared(ledger_path)
    kill_worker(ledger_path, run_id, stop)
    with Ledger.open(ledger_path) as ledger:
        crashed_fence = ledger.run(run_id).fence
        report = resume(
            ledger,
            run_id,
            worker="worker-a",
            binding=BINDING,
            find_receipt=lambda attempt: None,
            ttl_ms=600_000,
        )
        assert report.lease.fence == crashed_fence + 1
        assert [e.seq for e in ledger.events(run_id)] == list(
            range(1, len(ledger.events(run_id)) + 1)
        )
