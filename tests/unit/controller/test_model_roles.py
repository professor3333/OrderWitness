"""The comparison's other model arms: the general agent and the one-shot answer (ADR 0025)."""

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from orderwitness.context.rank import RankedTest
from orderwitness.controller.job import (
    PROMPTS,
    JobEnd,
    JobReport,
    JobStores,
    LoopStop,
    ModelRole,
    investigate,
    job_policy,
)
from orderwitness.controller.steps import Actor
from orderwitness.controller.submit import Nomination
from orderwitness.controller.summary import summarize
from orderwitness.ledger.budget import DEFAULT_BUDGET
from orderwitness.ledger.records import RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.prompts import load
from orderwitness.providers.base import TransientProviderError
from orderwitness.providers.recorded import RecordedOnly
from orderwitness.providers.scripted import STAND_IN_MODEL, Fail, ScriptedProvider
from orderwitness.tools.actions import ClaimLevel, StopReason
from tests.unit.controller.test_job import probe, stop, submit
from tests.unit.controller.world import (
    DECOY,
    IMAGE,
    POLLUTER,
    SETTING,
    STATE,
    TREE,
    VICTIM,
    World,
    incident,
    ranking,
)
from tests.unit.ledger.test_metered import ORDER


def run(
    ledger: Ledger,
    tmp_path: Path,
    world: World,
    role: ModelRole,
    provider: ScriptedProvider | RecordedOnly | None,
    *,
    reading: Sequence[RankedTest] | None = None,
    order: Sequence[str] = ORDER,
    replay: bool = False,
) -> JobReport:
    return investigate(
        ledger,
        JobStores.beside(tmp_path / "ledger.db"),
        world,
        incident(order),
        Path("unused"),
        source_tree=TREE,
        image=IMAGE,
        ranking=ranking(order=order) if reading is None else reading,
        provider=provider,
        role=role,
        replay=replay,
    )


def offered(schema: Mapping[str, Any]) -> set[str]:
    return set(schema["$defs"])


# The general agent ------------------------------------------------------------


def test_the_general_agent_narrows_restores_and_claims_by_its_own_choices(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider(
        [
            probe("pair", [0, 1]),
            probe("pair", [2]),
            probe("restore", [2], "H1"),
            submit("mechanism", ["E4", "E6"], "H1"),
        ]
    )
    world = World()
    report = run(ledger, tmp_path, world, ModelRole.REPLAYS, model)
    assert (report.end, report.decided_by) == (JobEnd.SUBMITTED, Actor.MODEL)
    assert report.submission is not None
    assert (report.submission.polluter, report.submission.handle) == (POLLUTER, STATE)
    assert [call[0] for call in world.calls] == [
        (VICTIM,),
        tuple(ORDER),
        (ORDER[0], ORDER[1], VICTIM),
        (POLLUTER, VICTIM),
        (POLLUTER, VICTIM),
        (POLLUTER, VICTIM),
    ]
    assert world.observed == [4]
    assert (report.decisions_paid, report.probes_paid) == (4, 6)


def test_the_general_agent_is_never_searched_for_and_gets_what_the_first_pair_shows(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([probe("pair", [2]), probe("restore", [2], "H2"), stop("inseparable")])
    world = World(observes=(SETTING,), rescuers=(SETTING,))
    report = run(ledger, tmp_path, world, ModelRole.REPLAYS, model)
    before, after, rescued = (request.schema for request in model.requests)
    assert not {"RestoreArgs", "SubmitDecision"} & offered(before)
    assert before["$defs"]["PairArgs"]["properties"]["ordered_ids"]["maxItems"] == len(ORDER) - 2
    assert after["$defs"]["RestoreArgs"]["properties"]["handle"]["enum"] == ["H1", "H2"]
    assert rescued["$defs"]["RestoreArgs"]["properties"]["handle"]["enum"] == ["H1"]
    assert "MechanismClaim" not in offered(after)
    assert rescued["$defs"]["MechanismClaim"]["properties"]["handle"]["enum"] == ["H2"]
    for schema in (before, after, rescued):
        assert not {"AloneArgs", "ObserveArgs"} & offered(schema)
    # It stopped with a rescue in hand, and the controller keeps only the pair it witnessed.
    assert report.submission is not None
    assert (report.submission.claim_level, report.decided_by) == (
        ClaimLevel.ORDER_WITNESS,
        Actor.POLICY,
    )


def test_the_general_agent_ends_after_two_decisions_that_teach_nothing(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([probe("pair", [0]), probe("pair", [0]), probe("pair", [0])])
    report = run(ledger, tmp_path, World(), ModelRole.REPLAYS, model)
    assert (report.end, report.stop) == (JobEnd.CLOSED, StopReason.NO_PROGRESS)
    assert (report.decisions_paid, report.probes_paid) == (3, 3)


def test_an_order_of_two_is_a_witnessed_pair_before_the_general_agent_is_asked(
    ledger: Ledger, tmp_path: Path
) -> None:
    order = (POLLUTER, VICTIM)
    world = World()
    model = ScriptedProvider([probe("restore", [0], "H1"), stop("inseparable")])
    run(ledger, tmp_path, world, ModelRole.REPLAYS, model, order=order)
    assert world.observed == [2]
    assert len(model.requests) == 2
    assert "PairArgs" not in offered(model.requests[0].schema)


# The one-shot answer ----------------------------------------------------------


def test_a_one_shot_model_names_a_cause_after_the_references_and_nothing_tests_it(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([submit("mechanism", ["E2"], "H2")])
    world = World(writes=(STATE, DECOY))
    report = run(ledger, tmp_path, world, ModelRole.ANSWER, model, reading=ranking((STATE, DECOY)))
    assert (report.end, report.decided_by, report.submission) == (
        JobEnd.NOMINATED,
        Actor.MODEL,
        None,
    )
    assert report.nomination == Nomination(
        schema_version=1,
        run_id=report.run_id,
        claim_level=ClaimLevel.MECHANISM,
        polluter=POLLUTER,
        victim=VICTIM,
        handle=DECOY,
    )
    assert len(world.calls) == 2
    assert (report.decisions_paid, report.probes_paid) == (1, 2)
    assert report.steps[-1].endswith("-> nominated, untested")
    assert "nothing here tested it" in summarize(report)
    stores = JobStores.beside(tmp_path / "ledger.db")
    assert stores.submissions.get(report.run_id) is None
    assert ledger.run(report.run_id).phase is RunPhase.VERIFYING


def test_a_one_shot_model_is_offered_a_claim_or_a_stop_and_no_experiment(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([stop("inseparable")])
    report = run(ledger, tmp_path, World(), ModelRole.ANSWER, model)
    (request,) = model.requests
    kinds = {"ProbeDecision", "EvidenceDecision", "ReadDecision", "LocateDecision"}
    assert not kinds & offered(request.schema)
    assert request.schema["$defs"]["MechanismClaim"]["properties"]["handle"]["enum"] == ["H1"]
    assert (report.end, report.stop) == (JobEnd.CLOSED, StopReason.INSEPARABLE)
    assert report.nomination is None


@pytest.mark.parametrize(
    "answer",
    [
        "the polluter is test 2",
        probe("pair", [2]),
        Fail(TransientProviderError("overloaded", retry_after_ms=1)),
        json.dumps(
            {
                "action": "submit",
                "args": {
                    "claim_level": "order_witness",
                    "polluter": 2,
                    "victim": 3,
                    "span_ids": [],
                    "evidence_ids": ["E2"],
                },
            }
        ),
    ],
    ids=["not JSON", "an experiment", "an outage", "another victim"],
)
def test_a_one_shot_model_gets_no_second_answer(
    ledger: Ledger, tmp_path: Path, answer: str | Fail
) -> None:
    # An outage is the first try and both retries failing, and it counts as the one answer.
    model = ScriptedProvider([answer] * (3 if isinstance(answer, Fail) else 1))
    world = World()
    report = run(ledger, tmp_path, world, ModelRole.ANSWER, model)
    assert (report.end, report.stop, report.nomination) == (
        JobEnd.CLOSED,
        LoopStop.NO_ANSWER,
        None,
    )
    assert (report.decisions_paid, len(world.calls)) == (1, 2)


def test_a_failure_that_does_not_reproduce_is_never_put_to_either_model(
    ledger: Ledger, tmp_path: Path
) -> None:
    for role in (ModelRole.ANSWER, ModelRole.REPLAYS):
        model = ScriptedProvider([])
        report = run(ledger, tmp_path, World(together=("absent",)), role, model)
        assert (report.end, report.stop) == (JobEnd.CLOSED, StopReason.NOT_REPRODUCIBLE)
        assert not model.requests


# Both -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "script"),
    [
        (ModelRole.ANSWER, [submit("order_witness", ["E2"])]),
        (ModelRole.REPLAYS, [probe("pair", [2]), submit("order_witness", ["E3"])]),
    ],
)
def test_a_finished_job_is_shown_again_without_a_model_or_a_replay(
    ledger: Ledger, tmp_path: Path, role: ModelRole, script: list[str]
) -> None:
    first = run(ledger, tmp_path, World(), role, ScriptedProvider(script))
    idle = World(stop_at=0)
    again = run(ledger, tmp_path, idle, role, RecordedOnly(STAND_IN_MODEL), replay=True)
    assert (again.end, again.steps, again.submission, again.nomination, again.spent) == (
        first.end,
        first.steps,
        first.submission,
        first.nomination,
        first.spent,
    )
    assert (again.decisions_paid, again.probes_paid) == (0, 0)


def test_each_role_is_a_policy_of_its_own_and_the_default_digest_does_not_name_it() -> None:
    digests = {}
    for role in ModelRole:
        system, task = (load(name) for name in PROMPTS[role])
        digests[role] = job_policy("a-model", DEFAULT_BUDGET, system, task, role=role)
    assert len(set(digests.values())) == 3
    system, task = (load(name) for name in PROMPTS[ModelRole.HANDLES])
    assert digests[ModelRole.HANDLES] == job_policy("a-model", DEFAULT_BUDGET, system, task)


def test_a_job_without_a_model_has_no_role_to_give(ledger: Ledger, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="without a model"):
        run(ledger, tmp_path, World(), ModelRole.ANSWER, None)
