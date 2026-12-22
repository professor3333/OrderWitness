"""The delivery worker's parts: one worker per ledger, what waits for a job, and stopping."""

import os
import signal
import stat
from pathlib import Path

import pytest

from orderwitness.intake.worker import (
    Stop,
    WorkerBusyError,
    exclusive,
    lock_path,
    waiting_for_a_job,
)
from orderwitness.ledger.records import Fetch, FetchCode, IntakeCode
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_deliveries import FIRST, SECOND, delivery

THIRD = "72d3162e-cc78-11e3-81ab-4c9367dc0960"


def test_a_second_worker_is_refused_while_the_first_holds_the_ledger(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.db"
    with exclusive(ledger):
        with (
            pytest.raises(WorkerBusyError, match=r"another worker holds the ledger"),
            exclusive(ledger),
        ):
            pass
        assert stat.S_IMODE(lock_path(ledger).stat().st_mode) == 0o600
    with exclusive(ledger):
        pass


def fetched(delivery_id: str, *, incident: bool) -> Fetch:
    code = FetchCode.CAPTURED if incident else FetchCode.NO_ARTIFACT
    return Fetch(
        installation=7,
        delivery_id=delivery_id,
        fetched_ms=0,
        code=code,
        reason="captured" if incident else "no artifact",
        stream_sha256="b" * 64 if incident else None,
        incident_digest="d" * 64 if incident else None,
    )


def test_only_deliveries_with_a_fetched_incident_wait_for_a_job_in_arrival_order(
    tmp_path: Path,
) -> None:
    clock = FakeClock()
    with Ledger.open(tmp_path / "ledger.db", clock=clock) as ledger:
        for run, delivery_id in enumerate((SECOND, FIRST, THIRD), start=5):
            ledger.record_delivery(delivery(delivery_id, workflow_run_id=run))
            clock.advance(1)
        ledger.record_delivery(
            delivery(
                "72d3162e-cc78-11e3-81ab-4c9367dc0961",
                code=IntakeCode.NOT_A_FAILURE,
                repository_id=None,
                sha=None,
                workflow_run_id=None,
                run_attempt=None,
            )
        )
        assert waiting_for_a_job(ledger) == ()
        ledger.record_fetch(fetched(FIRST, incident=True))
        ledger.record_fetch(fetched(SECOND, incident=True))
        ledger.record_fetch(fetched(THIRD, incident=False))
        assert [d.delivery_id for d in waiting_for_a_job(ledger)] == [SECOND, FIRST]


def test_sigterm_asks_the_worker_to_stop_and_the_old_handler_comes_back() -> None:
    before = signal.getsignal(signal.SIGTERM)
    with Stop().installed() as stop:
        assert not stop
        os.kill(os.getpid(), signal.SIGTERM)
        assert stop.wait(5)
        assert stop
    assert signal.getsignal(signal.SIGTERM) is before


def ctrl_c(stop: Stop) -> bool:
    os.kill(os.getpid(), signal.SIGINT)
    return stop.wait(5)


def test_a_second_ctrl_c_interrupts_at_once() -> None:
    with Stop().installed() as stop:
        assert ctrl_c(stop)
        with pytest.raises(KeyboardInterrupt):
            ctrl_c(stop)
