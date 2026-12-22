"""What ``ow status`` says about a ledger's runs, from the ledger alone."""

from pathlib import Path

from orderwitness.ledger.budget import Charge
from orderwitness.ledger.records import AttemptKind, IntakeCode, Lease, RunPhase
from orderwitness.ledger.status import delivery_lines, describe, event_lines, overview, utc
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from tests.unit.ledger.helpers import START_MS, FakeClock, admission
from tests.unit.ledger.test_deliveries import FIRST, SECOND, delivery
from tests.unit.ledger.test_fetches import fetch
from tests.unit.ledger.test_snapshots import denied, snapshot

TTL = 60_000
SPENT = Charge(decisions=1, input_tokens=900, output_tokens=40, api_microusd=1_250)
ASKED = Charge.decision(input_tokens=900, max_output_tokens=150, api_microusd=2_000)


def exploring(ledger: Ledger, job: str) -> Lease:
    run = ledger.admit(admission(job))
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.advance(lease, RunPhase.PREPARING)
    ledger.advance(lease, RunPhase.EXPLORING)
    return lease


def reserve(ledger: Ledger, lease: Lease, key: str, worst: Charge) -> None:
    kind = AttemptKind.DECISION if worst.decisions else AttemptKind.PROBE
    ledger.reserve(lease, key=key, kind=kind, action_digest=key, worst=worst)


def a_ledger(path: Path, clock: FakeClock) -> tuple[str, str]:
    """A run closed as cancelled, and one exploring with a replay in flight."""
    with Ledger.open(path, clock=clock) as ledger:
        done = exploring(ledger, "job-done")
        reserve(ledger, done, "d-1", ASKED)
        ledger.dispatch(done, "d-1")
        ledger.commit(done, "d-1", actual=SPENT, receipt_digest="a" * 64)
        reserve(ledger, done, "p-1", Charge.probe())
        ledger.release(done, "p-1")
        reserve(ledger, done, "p-2", Charge.probe())
        ledger.dispatch(done, "p-2")
        ledger.lose(done, "p-2")
        ledger.request_cancel(done.run_id, reason="the owner stopped it")
        ledger.conclude(done, Verdict.CANCELLED, reason="cancelled on request")
        clock.advance(1_000)
        open_ = exploring(ledger, "job-open")
        reserve(ledger, open_, "p-3", Charge.probe())
        ledger.dispatch(open_, "p-3")
    return done.run_id, open_.run_id


def test_the_overview_has_one_line_per_run_in_admission_order(
    ledger_path: Path, clock: FakeClock
) -> None:
    done, open_ = a_ledger(ledger_path, clock)
    with Ledger.read(ledger_path, clock=clock) as ledger:
        lines = overview(ledger)
    assert lines == [
        "2 runs",
        f"  {done}  closed as cancelled; 1 of 3 replays and 1 of 2 decisions spent;"
        f" admitted {utc(START_MS)}",
        f"  {open_}  exploring; held by worker-a until {utc(START_MS + 1_000 + TTL)};"
        f" 0 of 3 replays and 0 of 2 decisions spent; admitted {utc(START_MS + 1_000)}",
    ]


def test_an_empty_ledger_has_no_runs(ledger_path: Path, clock: FakeClock) -> None:
    with Ledger.open(ledger_path, clock=clock):
        pass
    with Ledger.read(ledger_path, clock=clock) as ledger:
        assert overview(ledger) == ["no runs"]


def test_a_closed_run_shows_its_spending_its_request_and_how_it_closed(
    ledger_path: Path, clock: FakeClock
) -> None:
    done, _ = a_ledger(ledger_path, clock)
    with Ledger.read(ledger_path, clock=clock) as ledger:
        lines = describe(ledger, done)
    assert lines[0] == f"run {done}: closed as cancelled"
    assert lines[6:] == [
        "  lease:     none; fence 1",
        "  spent:     1 of 3 replays, 1 of 2 decisions, 1 of 5 tool calls, 900 of 1000 input"
        " tokens, 40 of 200 output tokens, $0.001250 of $0.01",
        "  reserved:  nothing",
        "  attempts:  1 committed, 1 lost, 1 released (1 decision, 2 probe)",
        f"  cancel:    requested {utc(START_MS)} under fence 1: the owner stopped it",
        f"  closed:    {utc(START_MS)}: cancelled on request",
    ]


def test_an_open_run_shows_its_live_lease_and_what_is_in_flight(
    ledger_path: Path, clock: FakeClock
) -> None:
    _, open_ = a_ledger(ledger_path, clock)
    until = START_MS + 1_000 + TTL
    with Ledger.read(ledger_path, clock=clock) as ledger:
        lines = describe(ledger, open_)
    assert lines[0] == f"run {open_}: exploring; held by worker-a until {utc(until)}"
    assert f"  lease:     worker-a, fence 1, until {utc(until)} (live)" in lines
    assert "  reserved:  1 replay, 1 tool call" in lines
    assert lines[-1] == (
        f"  in flight: probe p-3, dispatched {utc(START_MS + 1_000)}, worst case 1 replay,"
        " 1 tool call"
    )
    clock.advance(TTL)
    with Ledger.read(ledger_path, clock=clock) as ledger:
        lines = describe(ledger, open_)
    assert lines[0] == f"run {open_}: exploring; worker-a's lease ended {utc(until)}"
    assert f"  lease:     worker-a, fence 1, until {utc(until)} (ended)" in lines


def test_the_event_log_names_every_charge(ledger_path: Path, clock: FakeClock) -> None:
    done, _ = a_ledger(ledger_path, clock)
    with Ledger.read(ledger_path, clock=clock) as ledger:
        lines = [line.split("  fence ", 1)[1] for line in event_lines(ledger, done)]
    assert lines == [
        "0  admitted  job job-done",
        f"1  lease_claimed  by worker-a until {utc(START_MS + TTL)}",
        "1  phase_changed  queued -> preparing",
        "1  phase_changed  preparing -> exploring",
        "1  reserved  decision d-1, worst case 1 decision, 900 input tokens, 150 output tokens,"
        " $0.002000",
        "1  dispatched  d-1",
        "1  committed  d-1, cost 1 decision, 900 input tokens, 40 output tokens, $0.001250,"
        " receipt aaaaaaaaaaaa",
        "1  reserved  probe p-1, worst case 1 replay, 1 tool call",
        "1  released  p-1, returned 1 replay, 1 tool call",
        "1  reserved  probe p-2, worst case 1 replay, 1 tool call",
        "1  dispatched  p-2",
        "1  lost  p-2, charged 1 replay, 1 tool call in full",
        "1  closed  as cancelled: cancelled on request",
    ]


def test_deliveries_are_listed_with_their_answers_in_the_order_received(
    tmp_path: Path, clock: FakeClock
) -> None:
    with Ledger.open(tmp_path / "ledger.db", clock=clock) as ledger:
        assert delivery_lines(ledger) == ["no deliveries"]
        ledger.record_delivery(delivery())
        clock.advance(1_000)
        ledger.record_delivery(delivery(SECOND, code=IntakeCode.FORK, reason="a fork", sha=None))
        lines = delivery_lines(ledger)
    assert lines == [
        "2 deliveries: 1 recorded, 1 refused",
        f"  {utc(START_MS)}  installation 7  {FIRST}  workflow_run: recorded: a failed run"
        f" (repository 11, commit {'c' * 12})",
        "    not fetched yet",
        f"  {utc(START_MS + 1_000)}  installation 7  {SECOND}  workflow_run: refused, fork: a fork",
    ]


def test_a_recorded_delivery_shows_what_fetching_it_gave(tmp_path: Path, clock: FakeClock) -> None:
    with Ledger.open(tmp_path / "ledger.db", clock=clock) as ledger:
        ledger.record_delivery(delivery())
        clock.advance(2_000)
        ledger.record_fetch(fetch())
        lines = delivery_lines(ledger)
    assert lines[-2:] == [
        f"    fetched {utc(START_MS + 2_000)}: captured: tests/t.py::test_v failed in call",
        "    commit not snapshotted yet",
    ]


def test_a_captured_delivery_shows_its_commits_latest_snapshot(
    tmp_path: Path, clock: FakeClock
) -> None:
    with Ledger.open(tmp_path / "ledger.db", clock=clock) as ledger:
        ledger.record_delivery(delivery())
        ledger.record_fetch(fetch())
        clock.advance(3_000)
        ledger.record_snapshot(denied())
        refused = delivery_lines(ledger)[-1]
        clock.advance(1_000)
        ledger.record_snapshot(snapshot())
        made = delivery_lines(ledger)[-1]
    assert refused == (
        f"    snapshot {utc(START_MS + 3_000)}: refused: GitHub answered 403 to the source archive,"
        " tried again by the next ow snapshot"
    )
    assert made == f"    snapshot {utc(START_MS + 4_000)}: snapshotted: 41 files (tree {'e' * 16})"
