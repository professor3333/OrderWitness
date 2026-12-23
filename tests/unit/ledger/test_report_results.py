"""The published operating reports agree with the runs whose ledgers they read (ADR 0047)."""

import json
from pathlib import Path

from orderwitness.ledger.report import Concern, Report

REPO = Path(__file__).resolve().parents[3]
RESULTS = REPO / "results" / "operating-report"
ARMS = ("plain", "fixed", "1.5b", "7b")
MODEL_RUN_DECISIONS = {"1.5b": 21, "7b": 52}
"""The model run's page, results/job-loop-models/README.md: model decisions per arm."""


def report(arm: str) -> Report:
    return Report.model_validate_json((RESULTS / f"{arm}.json").read_text(encoding="utf-8"))


def jobs(results: str) -> list[dict[str, object]]:
    found: list[dict[str, object]] = json.loads(
        (REPO / "results" / results / "jobs.json").read_text(encoding="utf-8")
    )["jobs"]
    return found


def test_the_leases_flagged_are_the_jobs_the_comparison_lost() -> None:
    lost = json.loads((REPO / "results/job-loop-plain/lost.json").read_text(encoding="utf-8"))
    for arm in ("plain", "fixed"):
        found = report(arm)
        assert {item.concern for item in found.attention} == {Concern.LEASE_EXPIRED}
        flagged = {item.text.split()[1] for item in found.attention}
        assert flagged == {job["run_id"] for job in lost["lost"] if job["arm"] == arm}
        assert all(item.text.endswith("with 1 attempt dispatched") for item in found.attention)
        assert found.now.expired_in_flight == len(flagged)


def test_every_committed_receipt_was_there_with_its_digest() -> None:
    for arm in ARMS:
        concerns = {item.concern for item in report(arm).attention}
        assert not concerns & {
            Concern.RECEIPT_MISSING,
            Concern.RECEIPT_ALTERED,
            Concern.ATTEMPT_LOST,
        }
    replays = sum(r.replays for arm in ARMS for r in report(arm).period.replays)
    decisions = sum(d.decisions for arm in ARMS for d in report(arm).period.decisions)
    assert (replays, decisions) == (1_063, 73)


def test_the_model_arms_decisions_are_the_model_runs() -> None:
    recorded = jobs("job-loop-models")
    for arm, count in MODEL_RUN_DECISIONS.items():
        found = report(arm)
        (decided,) = found.period.decisions
        assert decided.decisions == count
        assert {decided.model} == {job["model"] for job in recorded if job["arm"] == arm}
        assert {p.policy_hash for p in found.period.policies} == {
            job["policy_hash"] for job in recorded if job["arm"] == arm
        }
        assert found.period.admitted == sum(1 for job in recorded if job["arm"] == arm)

    def seconds(arm: str) -> tuple[float, float]:
        (decided,) = report(arm).period.decisions
        return round(decided.p50_ms / 1000, 1), round(decided.p95_ms / 1000, 1)

    # The page gives 5.2 s / 6.4 s and 24.2 s / 30.3 s. Its 7B median is the mean of the 26th and
    # 27th of 52; nearest rank takes the 26th.
    assert seconds("1.5b") == (5.2, 6.4)
    assert seconds("7b") == (24.1, 30.3)


def test_the_7b_arms_timeouts_are_the_only_concern_on_its_ledger() -> None:
    found = report("7b")
    assert [item.concern for item in found.attention] == [Concern.REPLAYS_FAILING]
    assert sum(r.timed_out for r in found.period.replays) == 7
    assert sum(r.unfinished for r in found.period.replays) == 0
    assert (found.previous_replays, found.previous_failures) == (0, 0)
    assert report("1.5b").attention == ()


def test_the_reports_cover_the_whole_of_their_runs() -> None:
    for arm in ARMS:
        found = report(arm)
        assert found.hours == 720
        assert sum(found.now.runs.values()) == found.period.admitted
