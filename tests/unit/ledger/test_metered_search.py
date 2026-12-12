"""A search is a ledger run: searched again it resumes, and a crash never buys more replays."""

import json
from pathlib import Path
from typing import Any

import pytest

from orderwitness.context.rank import RankedTest
from orderwitness.ledger.errors import StaleLeaseError
from orderwitness.ledger.metered import (
    LEASE_TTL_MS,
    WORKER,
    MeteredRunner,
    MeteredSearch,
    ReceiptStore,
    metered_search,
)
from orderwitness.ledger.records import AttemptState, RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.models.incident import IncidentManifest
from orderwitness.probe.search import SearchStatus
from tests.unit.ledger.test_metered import ORDER, TARGET, ScriptedRunner, WorkerStoppedError

TREE = "a" * 64
IMAGE = "sha256:" + "b" * 64


def incident() -> IncidentManifest:
    data: dict[str, Any] = {
        "schema_version": 1,
        "repository": "https://example.invalid/fixtures/scripted",
        "revision": "0" * 40,
        "runner": {"python_version": "3.12", "pytest_version": "9.2.0"},
        "order": ORDER,
        "victim": ORDER[-1],
        "signature": TARGET.model_dump(mode="json"),
    }
    return IncidentManifest.model_validate_json(json.dumps(data))


def searched(
    ledger: Ledger,
    store: ReceiptStore,
    runner: ScriptedRunner,
    *,
    budget: int = 24,
    image: str = IMAGE,
    ranking: list[RankedTest] | None = None,
) -> MeteredSearch:
    return metered_search(
        ledger,
        store,
        runner,
        Path("unused"),
        incident(),
        source_tree=TREE,
        image=image,
        budget=budget,
        ranking=ranking,
    )


@pytest.fixture
def store(tmp_path: Path) -> ReceiptStore:
    return ReceiptStore(tmp_path / "receipts")


def test_a_first_search_admits_a_run_and_pays_for_every_probe(
    ledger: Ledger, store: ReceiptStore
) -> None:
    result = searched(ledger, store, ScriptedRunner())
    assert result.report.polluter == "t.py::test_polluter"
    probes = len(result.report.probes)
    assert (result.resumed, result.paid, result.reused, result.lost) == (False, probes, 0, 0)
    assert result.spent.executions == probes
    assert result.limits.executions == 24
    assert ledger.run(result.run_id).phase is RunPhase.EXPLORING
    assert not any(probe.reused for probe in result.report.probes)


def test_the_same_search_again_resumes_and_spends_nothing(
    ledger: Ledger, store: ReceiptStore
) -> None:
    first = searched(ledger, store, ScriptedRunner())
    inner = ScriptedRunner()
    again = searched(ledger, store, inner)
    assert again.run_id == first.run_id
    assert inner.calls == []
    assert (again.resumed, again.paid, again.reused) == (True, 0, len(first.report.probes))
    assert again.spent == first.spent
    assert all(probe.reused for probe in again.report.probes)
    assert again.report.minimal == first.report.minimal


@pytest.mark.parametrize(
    "change",
    [
        {"budget": 30},
        {"image": "sha256:" + "c" * 64},
        {"ranking": [RankedTest(nodeid="t.py::test_polluter", score=4, reasons=())]},
    ],
    ids=["larger limit", "rebuilt image", "other strategy"],
)
def test_another_limit_image_or_strategy_is_a_new_job(
    ledger: Ledger, store: ReceiptStore, change: dict[str, Any]
) -> None:
    first = searched(ledger, store, ScriptedRunner())
    inner = ScriptedRunner()
    other = searched(ledger, store, inner, **change)
    assert other.run_id != first.run_id
    assert (other.resumed, other.reused) == (False, 0)
    assert inner.calls


def test_after_an_interruption_the_search_pays_only_for_what_is_missing(
    ledger: Ledger, store: ReceiptStore
) -> None:
    with pytest.raises(WorkerStoppedError):
        searched(ledger, store, ScriptedRunner(interrupt_at=3))
    inner = ScriptedRunner()
    result = searched(ledger, store, inner)
    assert result.report.polluter == "t.py::test_polluter"
    assert (result.resumed, result.reused, result.lost) == (True, 3, 1)
    assert result.paid == len(inner.calls) == len(result.report.probes) - 3
    assert result.spent.executions == len(result.report.probes) + 1


def test_a_lost_probe_shrinks_what_the_search_may_still_spend(
    ledger: Ledger, store: ReceiptStore
) -> None:
    with pytest.raises(WorkerStoppedError):
        searched(ledger, store, ScriptedRunner(interrupt_at=2), budget=3)
    result = searched(ledger, store, ScriptedRunner(), budget=3)
    assert result.report.status is SearchStatus.BUDGET_EXHAUSTED
    assert result.report.budget == 2
    assert result.spent.executions == result.limits.executions == 3
    lost = ledger.attempts(result.run_id, frozenset({AttemptState.LOST}))
    assert len(lost) == 1


def test_an_older_process_still_searching_is_fenced_out(
    ledger: Ledger, store: ReceiptStore
) -> None:
    first = searched(ledger, store, ScriptedRunner())
    older = ledger.claim(first.run_id, WORKER, ttl_ms=LEASE_TTL_MS)
    searched(ledger, store, ScriptedRunner())
    stale = MeteredRunner(
        ScriptedRunner(), ledger, store, run_id=first.run_id, lease=older, ttl_ms=LEASE_TTL_MS
    )
    for probe in first.report.probes:
        stale.run(Path("unused"), probe.order)
    with pytest.raises(StaleLeaseError):
        stale.run(Path("unused"), ORDER)
