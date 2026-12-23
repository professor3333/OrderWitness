"""What ``ow report`` says about a period of a job ledger, read without changing it (ADR 0047)."""

import sqlite3
from pathlib import Path

import pytest

from orderwitness.ledger.budget import DEFAULT_BUDGET, Charge
from orderwitness.ledger.decisions import DecisionOutcome, DecisionReceipt, DecisionStore
from orderwitness.ledger.metered import ReceiptStore
from orderwitness.ledger.records import (
    AttemptKind,
    AttemptState,
    IntakeCode,
    Lease,
    RunPhase,
)
from orderwitness.ledger.report import (
    HOUR_MS,
    UNANSWERED_AFTER_MS,
    Concern,
    Report,
    Stores,
    build,
    render,
)
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from orderwitness.providers.base import FinishReason, Usage
from orderwitness.sandbox import RunReceipt
from tests.unit.ledger.helpers import FakeClock, admission, as_version
from tests.unit.ledger.test_deliveries import FIRST, SECOND, delivery
from tests.unit.probe.test_classify import clean
from tests.unit.probe.test_classify import receipt as classified

TTL = 60_000
NODE = "tests/test_secret_module.py::test_hidden_name"
CANARY = "OW_REPORT_CANARY_7f3e"
MODEL = "qwen2.5-coder-1.5b-instruct-q4_k_m@3f891d6dd06b"


def exploring(ledger: Ledger, job: str, *, ttl_ms: int = TTL) -> Lease:
    run = ledger.admit(admission(job, budget=DEFAULT_BUDGET))
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=ttl_ms)
    ledger.advance(lease, RunPhase.PREPARING)
    ledger.advance(lease, RunPhase.EXPLORING)
    return lease


def replay(*, wall_ms: int = 100, image: str = "sha256:" + "1" * 64, **failure: bool) -> RunReceipt:
    """A replay of one test whose output names the test and a canary."""
    made = classified(
        (NODE,),
        clean(NODE),
        finished=not failure.get("unfinished", False),
        timed_out=failure.get("timed_out", False),
    )
    return made.model_copy(
        update={"wall_ms": wall_ms, "image": image, "output_tail": f"{NODE} {CANARY}"}
    )


def replayed(
    ledger: Ledger, store: ReceiptStore, lease: Lease, key: str, receipt: RunReceipt
) -> None:
    # Receipts of one run must differ, as real ones do: each names its own requested order.
    receipt = receipt.model_copy(update={"requested": (*receipt.requested, key)})
    ledger.reserve(lease, key=key, kind=AttemptKind.PROBE, action_digest=key, worst=Charge.probe())
    ledger.dispatch(lease, key)
    ledger.commit(lease, key, actual=Charge.probe(), receipt_digest=store.put(key, receipt))


def decided(ledger: Ledger, store: DecisionStore, lease: Lease, key: str, **fields: object) -> None:
    receipt = DecisionReceipt.model_validate(
        {
            "key": key,
            "request_digest": "d" * 64,
            "pinned_model": MODEL,
            "outcome": DecisionOutcome.REPLIED,
            "text": f"{CANARY} {NODE}",
            "finish": FinishReason.STOP,
            "usage": Usage(input_tokens=900, output_tokens=40),
            "wall_ms": 2_000,
            **fields,
        }
    )
    worst = Charge.decision(input_tokens=900, max_output_tokens=150)
    ledger.reserve(lease, key=key, kind=AttemptKind.DECISION, action_digest=key, worst=worst)
    ledger.dispatch(lease, key)
    ledger.commit(lease, key, actual=receipt.actual, receipt_digest=store.put(key, receipt))


def stores(ledger_path: Path) -> tuple[ReceiptStore, DecisionStore]:
    return (
        ReceiptStore(Path(f"{ledger_path}.receipts")),
        DecisionStore(Path(f"{ledger_path}.decisions")),
    )


def report_on(ledger_path: Path, clock: FakeClock, hours: int = 24) -> Report:
    with Ledger.read(ledger_path, clock=clock) as ledger:
        return build(ledger, Stores.beside(ledger_path), hours=hours)


def concerns(report: Report) -> list[Concern]:
    return [item.concern for item in report.attention]


def test_an_empty_ledger_needs_no_attention(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    report = report_on(ledger_path, clock)
    assert report.attention == ()
    assert report.now.runs == {}
    assert report.period.admitted == 0
    lines = render(report)
    assert "Nothing needs attention" in lines
    assert lines[0] == "Operating report: the 24 hours to 2027-01-15 08:00:00 UTC"


def test_reading_creates_nothing_beside_the_ledger(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    exploring(ledger, "job-1")
    before = sorted(p.name for p in ledger_path.parent.iterdir())
    report_on(ledger_path, clock)
    assert sorted(p.name for p in ledger_path.parent.iterdir()) == before


def test_the_queue_and_leases_are_read_as_they_stand(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    live = exploring(ledger, "job-live", ttl_ms=10 * HOUR_MS)
    ended = exploring(ledger, "job-ended")
    ledger.reserve(
        ended, key="p-1", kind=AttemptKind.PROBE, action_digest="p-1", worst=Charge.probe()
    )
    ledger.dispatch(ended, "p-1")
    done = exploring(ledger, "job-done")
    ledger.conclude(done, Verdict.CANCELLED, reason="stopped")
    ledger.admit(admission("job-queued"))
    clock.advance(2 * TTL)
    report = report_on(ledger_path, clock)
    assert report.now.runs == {"closed": 1, "exploring": 2, "queued": 1}
    assert (report.now.live_leases, report.now.expired_in_flight) == (1, 1)
    assert report.period.closed == {"cancelled": 1}
    assert report.period.lease_claims == 3
    assert concerns(report) == [Concern.LEASE_EXPIRED]
    assert ended.run_id in report.attention[0].text
    assert "1 attempt dispatched" in report.attention[0].text
    assert live.run_id not in report.attention[0].text


def test_a_live_lease_with_work_in_flight_is_not_a_concern(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    lease = exploring(ledger, "job-1")
    ledger.reserve(
        lease, key="p-1", kind=AttemptKind.PROBE, action_digest="p-1", worst=Charge.probe()
    )
    assert report_on(ledger_path, clock).attention == ()


def test_lost_attempts_are_charged_at_their_worst_case(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    lease = exploring(ledger, "job-1", ttl_ms=10 * HOUR_MS)
    for key in ("p-1", "p-2"):
        ledger.reserve(
            lease, key=key, kind=AttemptKind.PROBE, action_digest=key, worst=Charge.probe()
        )
        ledger.dispatch(lease, key)
        ledger.lose(lease, key)
    ledger.reserve(
        lease, key="p-3", kind=AttemptKind.PROBE, action_digest="p-3", worst=Charge.probe()
    )
    ledger.release(lease, "p-3")
    report = report_on(ledger_path, clock)
    settled = {(s.kind, s.state): (s.attempts, s.charged) for s in report.period.settled}
    assert settled == {
        (AttemptKind.PROBE, AttemptState.LOST): (2, Charge.probe() + Charge.probe()),
        (AttemptKind.PROBE, AttemptState.RELEASED): (1, Charge()),
    }
    assert concerns(report) == [Concern.ATTEMPT_LOST]
    assert "lost 2 attempts, charged at the worst case: 2 replays, 2 tool calls" in (
        report.attention[0].text
    )


def test_only_what_happened_in_the_period_is_counted(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    replays, _ = stores(ledger_path)
    old = exploring(ledger, "job-old", ttl_ms=100 * HOUR_MS)
    replayed(ledger, replays, old, "p-old", replay())
    ledger.record_delivery(delivery(FIRST, received_ms=clock.now))
    clock.advance(30 * HOUR_MS)
    new = exploring(ledger, "job-new", ttl_ms=10 * HOUR_MS)
    replayed(ledger, replays, new, "p-new", replay())
    report = report_on(ledger_path, clock)
    assert report.period.admitted == 1
    assert report.period.lease_claims == 1
    assert report.period.deliveries == {}
    assert [r.replays for r in report.period.replays] == [1]
    assert report.previous_replays == 1
    assert [p.admitted for p in report.period.policies] == [1]
    assert report_on(ledger_path, clock, hours=31).period.admitted == 2


def test_replays_are_summarized_per_image_from_their_receipts(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    replays, _ = stores(ledger_path)
    lease = exploring(ledger, "job-1", ttl_ms=10 * HOUR_MS)
    other = "sha256:" + "2" * 64
    for i, wall in enumerate((100, 300, 200, 4_000)):
        replayed(ledger, replays, lease, f"p-{i}", replay(wall_ms=wall))
    replayed(ledger, replays, lease, "p-t", replay(image=other, timed_out=True, wall_ms=15_000))
    replayed(ledger, replays, lease, "p-u", replay(image=other, unfinished=True))
    report = report_on(ledger_path, clock)
    summary = {r.image[-1]: r for r in report.period.replays}
    assert (summary["1"].replays, summary["1"].p50_ms, summary["1"].p95_ms) == (4, 200, 4_000)
    assert (summary["2"].timed_out, summary["2"].unfinished) == (1, 1)
    assert report.attention == ()


def test_decisions_are_summarized_per_pinned_model(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    _, decisions = stores(ledger_path)
    lease = exploring(ledger, "job-1", ttl_ms=10 * HOUR_MS)
    decided(ledger, decisions, lease, "d-1", retries=1)
    decided(ledger, decisions, lease, "d-2", finish=FinishReason.LENGTH, wall_ms=6_000)
    decided(
        ledger,
        decisions,
        lease,
        "d-3",
        outcome=DecisionOutcome.OUTAGE,
        text="",
        finish=None,
        usage=Usage(),
        wall_ms=1_000,
    )
    (summary,) = report_on(ledger_path, clock).period.decisions
    assert summary.model == MODEL
    assert (summary.decisions, summary.outages, summary.retries) == (3, 1, 1)
    assert summary.finishes == {"length": 1, "stop": 1}
    assert (summary.input_tokens, summary.output_tokens) == (1_800, 80)
    assert (summary.p50_ms, summary.p95_ms) == (2_000, 6_000)


def test_a_receipt_missing_or_not_the_one_committed_needs_attention(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    replays, _ = stores(ledger_path)
    lease = exploring(ledger, "job-1", ttl_ms=10 * HOUR_MS)
    for key in ("p-1", "p-2", "p-3"):
        replayed(ledger, replays, lease, key, replay())
    replays.path("p-1").unlink()
    replays.path("p-2").write_text(replay(wall_ms=1).model_dump_json(), encoding="utf-8")
    report = report_on(ledger_path, clock)
    assert concerns(report) == [Concern.RECEIPT_MISSING, Concern.RECEIPT_ALTERED]
    assert [r.replays for r in report.period.replays] == [1]


def test_a_receipt_that_does_not_parse_counts_as_altered(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    replays, _ = stores(ledger_path)
    lease = exploring(ledger, "job-1", ttl_ms=10 * HOUR_MS)
    replayed(ledger, replays, lease, "p-1", replay())
    replays.path("p-1").write_text("{", encoding="utf-8")
    assert concerns(report_on(ledger_path, clock)) == [Concern.RECEIPT_ALTERED]


def test_no_receipt_directory_means_every_committed_receipt_is_missing(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    lease = exploring(ledger, "job-1", ttl_ms=10 * HOUR_MS)
    ledger.reserve(
        lease, key="p-1", kind=AttemptKind.PROBE, action_digest="p-1", worst=Charge.probe()
    )
    ledger.dispatch(lease, "p-1")
    ledger.commit(lease, "p-1", actual=Charge.probe(), receipt_digest="a" * 64)
    report = report_on(ledger_path, clock)
    assert concerns(report) == [Concern.RECEIPT_MISSING]
    assert not Path(f"{ledger_path}.receipts").exists()


@pytest.mark.parametrize(
    ("before", "now", "flagged"),
    [
        ((10, 0), (10, 3), True),
        ((10, 0), (10, 2), False),
        ((10, 1), (10, 4), True),
        ((4, 2), (10, 5), False),
        ((0, 0), (3, 3), True),
    ],
)
def test_replay_failures_need_attention_when_they_rise(
    ledger: Ledger,
    ledger_path: Path,
    clock: FakeClock,
    before: tuple[int, int],
    now: tuple[int, int],
    flagged: bool,
) -> None:
    replays, _ = stores(ledger_path)
    for period, (count, failing) in enumerate((before, now)):
        lease = exploring(ledger, f"job-{period}", ttl_ms=10 * HOUR_MS)
        for i in range(count):
            receipt = replay(timed_out=True) if i < failing else replay()
            replayed(ledger, replays, lease, f"p-{period}-{i}", receipt)
        if period == 0:
            clock.advance(25 * HOUR_MS)
    report = report_on(ledger_path, clock)
    assert (report.previous_replays, report.previous_failures) == before
    assert (Concern.REPLAYS_FAILING in concerns(report)) is flagged


def test_a_publication_with_no_answer_needs_attention_after_ten_minutes(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    check = "c" * 64
    ledger.approve_check(
        check_digest=check, repository="o/r", sha="5" * 40, approver="Niroj33", lasts_ms=HOUR_MS
    )
    ledger.dispatch_publication(
        check_digest=check, repository="o/r", repository_id=11, sha="5" * 40
    )
    clock.advance(UNANSWERED_AFTER_MS - 1)
    assert report_on(ledger_path, clock).attention == ()
    clock.advance(1)
    report = report_on(ledger_path, clock)
    assert concerns(report) == [Concern.PUBLICATION_UNANSWERED]
    assert (report.now.unanswered_publications, report.period.approvals) == (1, 1)


def test_deliveries_are_counted_by_answer_and_waiting_ones_are_read_now(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    ledger.record_delivery(delivery(FIRST, received_ms=clock.now))
    ledger.record_delivery(
        delivery(
            SECOND,
            received_ms=clock.now,
            code=IntakeCode.NOT_A_FAILURE,
            reason="it passed",
            repository_id=None,
            sha=None,
            workflow_run_id=None,
            run_attempt=None,
        )
    )
    report = report_on(ledger_path, clock)
    assert report.period.deliveries == {"not_a_failure": 1, "recorded": 1}
    assert report.now.waiting_for_fetch == 1
    assert report.attention == ()


def test_an_older_ledger_is_read_as_it_is(ledger_path: Path, clock: FakeClock) -> None:
    with Ledger.open(ledger_path, clock=clock) as ledger:
        exploring(ledger, "job-1")
    db = sqlite3.connect(ledger_path)
    as_version(db, 1)
    db.close()
    report = report_on(ledger_path, clock)
    assert report.now.runs == {"exploring": 1}
    assert (report.period.deliveries, report.now.unanswered_publications) == ({}, 0)


def test_the_report_names_no_test_and_no_output(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    replays, decisions = stores(ledger_path)
    lease = exploring(ledger, "job-1", ttl_ms=10 * HOUR_MS)
    replayed(ledger, replays, lease, "p-1", replay(timed_out=True))
    decided(ledger, decisions, lease, "d-1")
    report = report_on(ledger_path, clock)
    for text in (report.model_dump_json(), "\n".join(render(report))):
        assert CANARY not in text
        assert "test_hidden_name" not in text
        assert "secret_module" not in text


def test_a_report_covers_at_least_an_hour(
    ledger: Ledger, ledger_path: Path, clock: FakeClock
) -> None:
    with pytest.raises(ValueError, match="at least one hour"):
        report_on(ledger_path, clock, hours=0)
