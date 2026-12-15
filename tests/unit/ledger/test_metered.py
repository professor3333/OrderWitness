"""Search paid for through the ledger: every probe reserved, stored and committed, none twice."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from orderwitness.ledger.budget import DEFAULT_BUDGET, ZERO, Charge
from orderwitness.ledger.durable import ReceiptStoreError
from orderwitness.ledger.errors import LedgerError
from orderwitness.ledger.metered import MeteredRunner, ReceiptStore, probe_key
from orderwitness.ledger.records import (
    AttemptKind,
    AttemptState,
    Lease,
    RunPhase,
    canonical_json,
    digest,
)
from orderwitness.ledger.resume import Binding, resume
from orderwitness.ledger.store import Ledger
from orderwitness.models import FailureSignature, Outcome, Phase
from orderwitness.models.handle import PLACEBO, StateHandle
from orderwitness.probe.search import SearchReport, SearchStatus, search_polluter
from orderwitness.recorder.events import parse_events
from orderwitness.sandbox import HandleState, Intervention, RunReceipt
from tests.unit.ledger.helpers import admission
from tests.unit.probe.test_classify import clean, phase, receipt, sig

TTL = 600_000
ORDER = ["t.py::test_a", "t.py::test_b", "t.py::test_polluter", "t.py::test_c", "t.py::test_victim"]
VICTIM = ORDER[-1]
TARGET = FailureSignature(
    phase=Phase.CALL, exception_type="builtins.AssertionError", location="t.py:9"
)
STATE = StateHandle(kind="env", name="OW_STATE")
BINDING = Binding(source_sha="886d7de", image="sha256:aaaa", policy_hash="policy-1")


class WorkerStoppedError(Exception):
    """Stands in for the worker being stopped halfway through a probe."""


class ScriptedRunner:
    """A world in which the victim fails exactly when test_polluter ran before it, unless the
    state the polluter changed, ``env:OW_STATE``, is restored at the victim's boundary."""

    def __init__(self, interrupt_at: int | None = None) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.interventions: list[Intervention | None] = []
        self.interrupt_at = interrupt_at

    def run(
        self, project: Path, order: Sequence[str], intervention: Intervention | None = None
    ) -> RunReceipt:
        if len(self.calls) == self.interrupt_at:
            raise WorkerStoppedError
        requested = tuple(order)
        self.calls.append(requested)
        self.interventions.append(intervention)
        phases: list[dict[str, Any]] = []
        for nodeid in requested[:-1]:
            phases += clean(nodeid)
        polluted = "t.py::test_polluter" in requested
        if intervention is not None:
            restores_it = intervention.handle == STATE
            phases.append(
                {
                    "event": "intervention",
                    "mode": intervention.mode,
                    "kind": intervention.handle.kind,
                    "name": intervention.handle.name,
                    "node": intervention.node,
                    "changed": polluted and restores_it,
                }
            )
            polluted = polluted and not restores_it
        if polluted:
            phases += [
                phase(VICTIM, "setup", "passed"),
                phase(VICTIM, "call", "failed", sig()),
                phase(VICTIM, "teardown", "passed"),
            ]
        else:
            phases += clean(VICTIM)
        return receipt(requested, phases)


OBSERVED = ("app.cache:entries", "app.config:MODE")


def observation(node: str, changed: Sequence[str]) -> dict[str, Any]:
    """The event an observing replay writes, as the recorder writes it."""
    return {
        "event": "observation",
        "node": node,
        "changed": list(changed),
        "report_truncated": False,
        "observed": 12,
        "snapshot_truncated": False,
        "skipped": 0,
        "withheld": 0,
        "unreachable": 0,
        "late_modules": 0,
        "snapshot_s": 0.002,
        "compare_s": 0.001,
        "retained_bytes": 2048,
    }


def observed(made: RunReceipt, node: str, changed: Sequence[str]) -> RunReceipt:
    """``made`` as an observing replay would have streamed it: the event just before ``node``."""
    events = [event.model_dump(mode="json") for event in made.events]
    at = next(i for i, event in enumerate(events) if event.get("nodeid") == node)
    events.insert(at, observation(node, changed))
    raw = "".join(json.dumps(dict(e, seq=i)) + "\n" for i, e in enumerate(events, start=1))
    return made.model_copy(update={"events": parse_events(raw.encode())})


class ObservingRunner(ScriptedRunner):
    """The scripted world, able to observe: the polluter also changes two attributes."""

    def __init__(self, interrupt_at: int | None = None) -> None:
        super().__init__(interrupt_at)
        self.observed: list[str | None] = []

    def run(
        self,
        project: Path,
        order: Sequence[str],
        intervention: Intervention | None = None,
        *,
        observe: str | None = None,
    ) -> RunReceipt:
        made = super().run(project, order, intervention)
        self.observed.append(observe)
        if observe is None:
            return made
        return observed(made, observe, OBSERVED if "t.py::test_polluter" in order[:-1] else ())


def started(ledger: Ledger) -> Lease:
    run = ledger.admit(admission(budget=DEFAULT_BUDGET))
    lease = ledger.claim(run.run_id, "worker-a", ttl_ms=TTL)
    ledger.advance(lease, RunPhase.PREPARING)
    ledger.advance(lease, RunPhase.EXPLORING)
    return lease


def metered(
    inner: ScriptedRunner, ledger: Ledger, store: ReceiptStore, lease: Lease | None, run_id: str
) -> MeteredRunner:
    return MeteredRunner(inner, ledger, store, run_id=run_id, lease=lease, ttl_ms=TTL)


def search(runner: MeteredRunner) -> SearchReport:
    return search_polluter(runner, Path("unused"), ORDER, TARGET)


def resumed(ledger: Ledger, run_id: str, store: ReceiptStore) -> Lease:
    return resume(
        ledger, run_id, worker="worker-a", binding=BINDING, find_receipt=store.find, ttl_ms=TTL
    ).lease


def test_every_probe_is_paid_for_stored_and_committed(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    runner = metered(ScriptedRunner(), ledger, store, lease, lease.run_id)
    report = search(runner)
    assert report.status is SearchStatus.POLLUTER_FOUND
    assert report.polluter == "t.py::test_polluter"
    probes = len(report.probes)
    state = ledger.run(lease.run_id)
    assert state.spent == Charge(executions=probes, tool_calls=probes)
    assert state.reserved == ZERO
    attempts = ledger.attempts(lease.run_id)
    assert [a.state for a in attempts] == [AttemptState.COMMITTED] * probes
    for index, (attempt, probe) in enumerate(zip(attempts, report.probes, strict=True)):
        assert attempt.key == probe_key(lease.run_id, index, probe.order)
        stored = store.get(attempt.key)
        assert stored is not None
        assert stored[0] == attempt.receipt_digest
    assert runner.reused == []


def test_searching_again_reuses_every_receipt_and_spends_nothing(
    ledger: Ledger, tmp_path: Path
) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    first = search(metered(ScriptedRunner(), ledger, store, lease, lease.run_id))
    spent = ledger.run(lease.run_id).spent
    inner = ScriptedRunner()
    again = metered(inner, ledger, store, resumed(ledger, lease.run_id, store), lease.run_id)
    second = search(again)
    assert inner.calls == []
    assert again.reused == list(range(len(first.probes)))
    assert ledger.run(lease.run_id).spent == spent
    assert (second.status, second.minimal) == (first.status, first.minimal)
    assert [p.order for p in second.probes] == [p.order for p in first.probes]


def test_an_interrupted_probe_is_charged_and_the_rerun_pays_only_for_the_rest(
    ledger: Ledger, tmp_path: Path
) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    with pytest.raises(WorkerStoppedError):
        search(metered(ScriptedRunner(interrupt_at=3), ledger, store, lease, lease.run_id))
    assert [a.state for a in ledger.attempts(lease.run_id)][-1] is AttemptState.LOST
    inner = ScriptedRunner()
    runner = metered(inner, ledger, store, resumed(ledger, lease.run_id, store), lease.run_id)
    report = search(runner)
    assert report.polluter == "t.py::test_polluter"
    assert runner.reused == [0, 1, 2]
    assert len(inner.calls) == len(report.probes) - 3
    assert ledger.run(lease.run_id).spent.executions == len(report.probes) + 1
    retried = probe_key(lease.run_id, 3, report.probes[3].order, attempt=2)
    assert ledger.attempt(retried).state is AttemptState.COMMITTED


def test_a_receipt_written_before_a_crash_is_committed_on_resume(
    ledger: Ledger, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    real_commit = Ledger.commit

    def die_before_commit(self: Ledger, *args: Any, **kwargs: Any) -> Any:
        raise WorkerStoppedError

    monkeypatch.setattr(Ledger, "commit", die_before_commit)
    with pytest.raises(WorkerStoppedError):
        search(metered(ScriptedRunner(), ledger, store, lease, lease.run_id))
    monkeypatch.setattr(Ledger, "commit", real_commit)
    (dispatched,) = ledger.attempts(lease.run_id, frozenset({AttemptState.DISPATCHED}))
    report = resume(
        ledger,
        lease.run_id,
        worker="worker-a",
        binding=BINDING,
        find_receipt=store.find,
        ttl_ms=TTL,
    )
    assert report.committed == (dispatched.key,)
    assert ledger.run(lease.run_id).spent == Charge.probe()


def test_a_closed_run_rebuilds_its_report_from_receipts_alone(
    ledger: Ledger, tmp_path: Path
) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    first = search(metered(ScriptedRunner(), ledger, store, lease, lease.run_id))
    inner = ScriptedRunner()
    rebuilt = search(metered(inner, ledger, store, None, lease.run_id))
    assert inner.calls == []
    assert rebuilt.minimal == first.minimal


def test_without_a_lease_a_missing_probe_is_refused(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    with pytest.raises(ReceiptStoreError, match="never committed"):
        search(metered(ScriptedRunner(), ledger, store, None, lease.run_id))


def test_a_stored_receipt_that_changed_is_refused(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    search(metered(ScriptedRunner(), ledger, store, lease, lease.run_id))
    first = ledger.attempts(lease.run_id)[0]
    stored = store.path(first.key)
    stored.write_text(stored.read_text().replace('"wall_ms":10', '"wall_ms":11'))
    with pytest.raises(ReceiptStoreError, match="not the one committed"):
        search(metered(ScriptedRunner(), ledger, store, None, lease.run_id))


def test_an_open_attempt_must_be_reconciled_first(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    key = probe_key(lease.run_id, 0, ORDER)
    ledger.reserve(
        lease,
        key=key,
        kind=AttemptKind.PROBE,
        action_digest="x",
        worst=Charge.probe(),
    )
    with pytest.raises(LedgerError, match="resume the run first"):
        search(metered(ScriptedRunner(), ledger, store, lease, lease.run_id))


def test_a_lease_for_another_run_is_refused(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    with pytest.raises(ValueError, match="another run"):
        metered(ScriptedRunner(), ledger, ReceiptStore(tmp_path), lease, "r-other")


def test_a_restore_probe_is_paid_for_under_its_own_key(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    inner = ScriptedRunner()
    runner = metered(inner, ledger, ReceiptStore(tmp_path), lease, lease.run_id)
    pair = ("t.py::test_polluter", VICTIM)
    restore = Intervention("restore", STATE, VICTIM)
    assert runner.run(Path("unused"), pair).phases(VICTIM)[1].outcome is Outcome.FAILED
    first = runner.last_key
    restored = runner.run(Path("unused"), pair, restore)
    assert restored.phases(VICTIM)[1].outcome is Outcome.PASSED
    assert [i.changed for i in restored.interventions] == [True]
    assert inner.interventions == [None, restore]
    assert runner.last_key == probe_key(lease.run_id, 1, pair, intervention=restore)
    assert first == probe_key(lease.run_id, 0, pair) != runner.last_key
    assert ledger.run(lease.run_id).spent == Charge.probe() + Charge.probe()


def test_a_probe_without_a_restore_keeps_the_key_it_always_had() -> None:
    order = ("t.py::test_polluter", VICTIM)
    legacy = f"r1/probe/0/{digest(canonical_json(list(order)))[:16]}"
    assert probe_key("r1", 0, order) == legacy
    restore = Intervention("restore", STATE, VICTIM)
    assert probe_key("r1", 0, order, intervention=restore) != legacy


def test_a_stored_restore_answers_only_the_same_restore(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path)
    pair = ("t.py::test_polluter", VICTIM)
    restore = Intervention("restore", STATE, VICTIM)
    metered(ScriptedRunner(), ledger, store, lease, lease.run_id).run(Path("unused"), pair, restore)
    again = metered(ScriptedRunner(), ledger, store, lease, lease.run_id)
    again.run(Path("unused"), pair, restore)
    assert again.reused == [0]
    other = metered(ScriptedRunner(), ledger, store, lease, lease.run_id)
    other.run(Path("unused"), pair)
    assert other.reused == []


@pytest.mark.parametrize(
    "intervention",
    [
        Intervention("restore", PLACEBO, VICTIM),
        Intervention("transfer", STATE, VICTIM, HandleState(present=True, value="1")),
        Intervention("capture", STATE, VICTIM),
    ],
    ids=["sham", "transfer", "capture"],
)
def test_sham_transfer_and_capture_belong_to_the_verifier(
    ledger: Ledger, tmp_path: Path, intervention: Intervention
) -> None:
    lease = started(ledger)
    inner = ScriptedRunner()
    runner = metered(inner, ledger, ReceiptStore(tmp_path), lease, lease.run_id)
    with pytest.raises(ValueError, match="verifier"):
        runner.run(Path("unused"), ("t.py::test_polluter", VICTIM), intervention)
    assert not inner.calls
    assert not ledger.attempts(lease.run_id)


PAIR = ("t.py::test_polluter", VICTIM)


def test_an_observing_probe_is_paid_for_under_its_own_key(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    inner = ObservingRunner()
    runner = metered(inner, ledger, ReceiptStore(tmp_path), lease, lease.run_id)
    assert runner.run(Path("unused"), PAIR).observation is None
    plain = runner.last_key
    seen = runner.run(Path("unused"), PAIR, observe=VICTIM).observation
    assert seen is not None
    assert (seen.node, seen.changed) == (VICTIM, OBSERVED)
    assert inner.observed == [None, VICTIM]
    assert runner.last_key == probe_key(lease.run_id, 1, PAIR, observe=VICTIM)
    assert plain == probe_key(lease.run_id, 0, PAIR) != runner.last_key
    assert ledger.run(lease.run_id).spent == Charge.probe() + Charge.probe()


def test_observing_is_part_of_what_a_stored_receipt_answers(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path)
    metered(ObservingRunner(), ledger, store, lease, lease.run_id).run(
        Path("unused"), PAIR, observe=VICTIM
    )
    again = metered(ObservingRunner(), ledger, store, lease, lease.run_id)
    assert again.run(Path("unused"), PAIR, observe=VICTIM).observation is not None
    assert again.reused == [0]
    other = metered(ObservingRunner(), ledger, store, lease, lease.run_id)
    assert other.run(Path("unused"), PAIR).observation is None
    assert other.reused == []


def test_a_runner_that_cannot_observe_is_refused_before_anything_is_reserved(
    ledger: Ledger, tmp_path: Path
) -> None:
    lease = started(ledger)
    inner = ScriptedRunner()
    runner = metered(inner, ledger, ReceiptStore(tmp_path), lease, lease.run_id)
    with pytest.raises(TypeError, match="cannot observe"):
        runner.run(Path("unused"), PAIR, observe=VICTIM)
    assert not inner.calls
    assert not ledger.attempts(lease.run_id)


@pytest.mark.parametrize("order", [PAIR[:1], ()], ids=["not the victim", "no order"])
def test_a_probe_observes_only_before_its_victim(
    ledger: Ledger, tmp_path: Path, order: tuple[str, ...]
) -> None:
    lease = started(ledger)
    inner = ObservingRunner()
    runner = metered(inner, ledger, ReceiptStore(tmp_path), lease, lease.run_id)
    with pytest.raises(ValueError, match="before its victim"):
        runner.run(Path("unused"), order, observe=VICTIM)
    assert not inner.calls


def test_a_replay_of_an_observing_probe_needs_no_runner_able_to_observe(
    ledger: Ledger, tmp_path: Path
) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path)
    metered(ObservingRunner(), ledger, store, lease, lease.run_id).run(
        Path("unused"), PAIR, observe=VICTIM
    )
    inner = ScriptedRunner()
    replay = metered(inner, ledger, store, None, lease.run_id)
    assert replay.run(Path("unused"), PAIR, observe=VICTIM).observation is not None
    assert replay.reused == [0]
    assert not inner.calls
