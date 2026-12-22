"""A cancelled job (ADR 0027): it stops before its next paid step and freezes nothing."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from orderwitness.controller.job import JobEnd, JobStores, LoopStop
from orderwitness.controller.summary import summarize
from orderwitness.ledger.records import AttemptState, EventKind, RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from orderwitness.providers.base import CallLimits, Message, ProviderReply
from orderwitness.providers.scripted import ScriptedProvider
from orderwitness.sandbox import Intervention, RunReceipt
from tests.unit.controller.test_job import probe, run
from tests.unit.controller.world import DECOY, STATE, World, ranking
from tests.unit.ledger.test_metered import WorkerStoppedError

REASON = "the owner withdrew the incident"


def request(ledger: Ledger) -> None:
    """What ``ow cancel`` does from another process: record the request, holding no lease."""
    (only,) = ledger.runs()
    ledger.request_cancel(only.run_id, reason=REASON)


class Cancelling(World):
    """The suite, with a cancellation requested elsewhere while a given replay runs."""

    def __init__(self, ledger: Ledger, *, during: int, **world: Any) -> None:
        super().__init__(**world)
        self.ledger = ledger
        self.during = during

    def run(
        self,
        project: Path,
        order: Sequence[str],
        intervention: Intervention | None = None,
        *,
        observe: str | None = None,
    ) -> RunReceipt:
        receipt = super().run(project, order, intervention, observe=observe)
        if len(self.calls) == self.during:
            request(self.ledger)
        return receipt


class CancellingModel(ScriptedProvider):
    """A model whose first decision is still being made when the request arrives."""

    def __init__(self, ledger: Ledger, script: Sequence[str]) -> None:
        super().__init__(script)
        self.ledger = ledger

    def decide(
        self, messages: Sequence[Message], schema: Mapping[str, Any], limits: CallLimits
    ) -> ProviderReply:
        reply = super().decide(messages, schema, limits)
        if len(self.requests) == 1:
            request(self.ledger)
        return reply


def test_a_job_cancelled_mid_search_stops_before_its_next_replay(
    ledger: Ledger, tmp_path: Path
) -> None:
    world = Cancelling(ledger, during=3)
    report = run(ledger, tmp_path, world)
    assert (report.end, report.stop, report.verdict) == (
        JobEnd.CLOSED,
        LoopStop.CANCELLED,
        Verdict.CANCELLED,
    )
    assert len(world.calls) == 3
    assert (report.probes_paid, len(report.steps), report.spent.executions) == (3, 3, 3)
    state = ledger.run(report.run_id)
    assert (state.phase, state.verdict) == (RunPhase.CLOSED, Verdict.CANCELLED)
    assert {a.state for a in ledger.attempts(report.run_id)} == {AttemptState.COMMITTED}
    closing = ledger.events(report.run_id)[-1]
    assert closing.kind is EventKind.CLOSED
    assert closing.data()["reason"].endswith(REASON)
    assert summarize(report).splitlines()[0] == (
        "job closed: cancelled on request; it froze nothing, and every step it took stays in"
        " the ledger"
    )


def test_a_cancelled_job_freezes_no_claim_though_it_witnessed_the_pair(
    ledger: Ledger, tmp_path: Path
) -> None:
    report = run(ledger, tmp_path, Cancelling(ledger, during=3))
    assert '"outcome":"target_fail"' in report.steps[2]
    assert (report.submission, report.nomination, report.decided_by) == (None, None, None)
    assert JobStores.beside(tmp_path / "ledger.db").submissions.get(report.run_id) is None


def test_a_request_after_the_last_replay_closes_the_run_instead_of_freezing_its_claim(
    ledger: Ledger, tmp_path: Path
) -> None:
    world = Cancelling(ledger, during=5)
    report = run(ledger, tmp_path, world)
    assert len(world.calls) == 5
    assert (report.end, report.stop, report.submission) == (
        JobEnd.CLOSED,
        LoopStop.CANCELLED,
        None,
    )
    assert ledger.run(report.run_id).verdict is Verdict.CANCELLED
    assert JobStores.beside(tmp_path / "ledger.db").submissions.get(report.run_id) is None


def test_a_model_decision_after_the_request_is_never_asked_for(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = CancellingModel(ledger, ["not an action", probe("restore", [2], "H1")])
    report = run(
        ledger,
        tmp_path,
        World(writes=(STATE, DECOY)),
        provider=model,
        reading=ranking((STATE, DECOY)),
    )
    assert (report.stop, report.verdict) == (LoopStop.CANCELLED, Verdict.CANCELLED)
    assert len(model.requests) == 1
    assert report.decisions_paid == 1


def test_a_job_resumed_after_the_request_pays_for_nothing_more(
    ledger: Ledger, tmp_path: Path
) -> None:
    with pytest.raises(WorkerStoppedError):
        run(ledger, tmp_path, World(stop_at=2))
    request(ledger)
    idle = World()
    report = run(ledger, tmp_path, idle)
    assert report.resumed
    assert (report.stop, report.verdict) == (LoopStop.CANCELLED, Verdict.CANCELLED)
    assert idle.calls == []
    states = [attempt.state for attempt in ledger.attempts(report.run_id)]
    assert states == [AttemptState.COMMITTED, AttemptState.COMMITTED, AttemptState.LOST]


def test_a_cancelled_job_replays_as_it_was_and_pays_for_nothing(
    ledger: Ledger, tmp_path: Path
) -> None:
    first = run(ledger, tmp_path, Cancelling(ledger, during=3))
    events = len(ledger.events(first.run_id))
    idle = World(stop_at=0)
    again = run(ledger, tmp_path, idle)
    assert again.resumed
    assert (again.steps, again.stop, again.verdict, again.spent) == (
        first.steps,
        LoopStop.CANCELLED,
        Verdict.CANCELLED,
        first.spent,
    )
    assert (again.probes_paid, again.probes_reused, idle.calls) == (0, 3, [])
    assert len(ledger.events(first.run_id)) == events
