"""The job loop: references, the fixed fast path, model decisions, stop rules and resumption."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from orderwitness.context.rank import RankedTest
from orderwitness.context.writes import StateWrite, WriteKind
from orderwitness.controller.job import (
    JobEnd,
    JobReport,
    JobStores,
    LoopStop,
    ended_run,
    investigate,
    job_identity,
)
from orderwitness.controller.steps import Actor
from orderwitness.controller.summary import summarize
from orderwitness.ledger.budget import DEFAULT_BUDGET, Budget
from orderwitness.ledger.errors import LedgerError, UnknownRunError
from orderwitness.ledger.records import AttemptKind, AttemptState, RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from orderwitness.prompts import SYSTEM, load
from orderwitness.providers.recorded import RecordedOnly
from orderwitness.providers.scripted import ScriptedProvider
from orderwitness.tools.actions import ClaimLevel, EvidenceField, StopReason
from tests.unit.controller.world import (
    DECOY,
    IMAGE,
    NOISE,
    POLLUTER,
    SETTING,
    STATE,
    TREE,
    VICTIM,
    World,
    incident,
    ranking,
)
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_metered import ORDER, WorkerStoppedError

FIELDS = [field.value for field in EvidenceField]


def probe(recipe: str, ordered: Sequence[int] = (), handle: str | None = None, **say: str) -> str:
    args: dict[str, Any] = {"recipe": recipe, "victim_id": 4}
    if ordered:
        args["ordered_ids"] = list(ordered)
    if handle is not None:
        args["handle"] = handle
    return json.dumps({"action": "probe", "args": args, **say})


def submit(level: str, evidence: Sequence[str], handle: str | None = None) -> str:
    args: dict[str, Any] = {
        "claim_level": level,
        "polluter": 2,
        "victim": 4,
        "span_ids": [],
        "evidence_ids": list(evidence),
    }
    if handle is not None:
        args["handle"] = handle
    return json.dumps({"action": "submit", "args": args})


def stop(reason: str) -> str:
    return json.dumps({"action": "stop", "args": {"reason": reason}})


def run(
    ledger: Ledger,
    tmp_path: Path,
    world: World,
    *,
    provider: ScriptedProvider | None = None,
    reading: list[RankedTest] | None = None,
    budget: Budget = DEFAULT_BUDGET,
    order: Sequence[str] = ORDER,
    named: frozenset[str] = frozenset(),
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
        named=named,
        provider=provider,
        budget=budget,
    )


def test_a_clear_single_key_case_finishes_on_the_fixed_path_with_no_model_call(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([])
    world = World()
    report = run(ledger, tmp_path, world, provider=model)
    assert (report.end, report.decided_by) == (JobEnd.SUBMITTED, Actor.POLICY)
    submission = report.submission
    assert submission is not None
    assert (submission.claim_level, submission.polluter, submission.victim, submission.handle) == (
        ClaimLevel.MECHANISM,
        POLLUTER,
        VICTIM,
        STATE,
    )
    assert not model.requests
    assert (report.decisions_paid, report.probes_paid) == (0, 5)
    assert [call[0] for call in world.calls] == [
        (VICTIM,),
        tuple(ORDER),
        (POLLUTER, VICTIM),
        (POLLUTER, VICTIM),
        (POLLUTER, VICTIM),
    ]
    assert world.observed == [3]
    assert world.calls[4][1] is not None
    assert world.calls[4][1].handle == STATE
    assert ledger.run(report.run_id).phase is RunPhase.VERIFYING
    stored = JobStores.beside(tmp_path / "ledger.db").submissions.get(report.run_id)
    assert stored is not None
    assert stored[1] == submission


def test_with_two_keys_the_model_chooses_and_a_failed_prediction_changes_its_next_probe(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider(
        [
            probe("restore", [2], "H2", prediction="restoring H2 rescues the victim"),
            probe("restore", [2], "H1", prediction="restoring H1 rescues the victim"),
            submit("mechanism", ["E3", "E6"], "H1"),
        ]
    )
    world = World(writes=(STATE, DECOY))
    report = run(ledger, tmp_path, world, provider=model, reading=ranking((STATE, DECOY)))
    assert (report.end, report.decided_by) == (JobEnd.SUBMITTED, Actor.MODEL)
    assert report.submission is not None
    assert report.submission.handle == STATE
    assert report.decisions_paid == 3
    assert report.probes_paid == 6
    assert '"recipe":"observe"' in report.steps[3]
    assert '"handle":"H2"' in report.steps[4]
    assert '"outcome":"target_fail"' in report.steps[4]
    assert '"outcome":"pass"' in report.steps[5]
    second = model.requests[1].messages[1].content
    assert 'predicting "restoring H2 rescues the victim"' in second
    assert (
        "WITNESSED PAIR: test 2, then the victim fails with the target failure (receipt E3)"
        in second
    )
    assert "H1 = env:OW_STATE, written by test 2\n" in second
    assert "H2 = env:OW_DECOY, written by test 2 (restored in step 5; not again)" in second


def test_the_model_is_held_to_restores_of_the_witnessed_pair_on_handles_not_yet_tried(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider(
        [probe("restore", [2], "H2", prediction="H2 rescues"), stop("inseparable")]
    )
    world = World(writes=(STATE, DECOY))
    run(ledger, tmp_path, world, provider=model, reading=ranking((STATE, DECOY)))
    first, second = (request.schema["$defs"] for request in model.requests)
    assert set(first["ProbeDecision"]["properties"]["args"]["discriminator"]["mapping"]) == {
        "restore"
    }
    assert first["RestoreArgs"]["properties"]["ordered_ids"]["items"]["enum"] == [2]
    assert first["RestoreArgs"]["properties"]["handle"]["enum"] == ["H1", "H2"]
    assert second["RestoreArgs"]["properties"]["handle"]["enum"] == ["H1"]
    assert "prediction" in first["ProbeDecision"]["required"]
    assert first["WitnessClaim"]["properties"]["polluter"]["enum"] == [2]


def test_a_model_is_offered_only_the_handles_the_witnessed_polluter_writes(
    ledger: Ledger, tmp_path: Path
) -> None:
    reading = ranking((STATE, DECOY))
    foreign = StateWrite(kind=WriteKind.ENV_KEY, target="OW_FOREIGN", line=3)
    reading[1] = RankedTest(
        nodeid=ORDER[1], score=2, reasons=("writes OW_FOREIGN (line 3)",), writes=(foreign,)
    )
    replies = [probe("restore", [2], handle) for handle in ("H1", "H2")]
    model = ScriptedProvider([*replies, stop("inseparable")])
    world = World(writes=(STATE, DECOY), rescuers=())
    run(ledger, tmp_path, world, provider=model, reading=reading)
    offered = [request.schema["$defs"] for request in model.requests]
    restorable = [
        defs["RestoreArgs"]["properties"]["handle"]["enum"] if "RestoreArgs" in defs else []
        for defs in offered
    ]
    assert restorable == [["H1", "H2"], ["H2"], []]
    assert all("OW_FOREIGN" not in request.messages[1].content for request in model.requests)


def test_a_mechanism_claim_is_offered_only_for_a_handle_whose_restore_rescued(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider(
        [
            probe("restore", [2], "H2", prediction="H2 rescues"),
            probe("restore", [2], "H1", prediction="H1 rescues"),
            submit("mechanism", ["E3", "E6"], "H1"),
        ]
    )
    world = World(writes=(STATE, DECOY))
    report = run(ledger, tmp_path, world, provider=model, reading=ranking((STATE, DECOY)))
    offered = [request.schema["$defs"] for request in model.requests]
    claims = [
        set(defs["SubmitDecision"]["properties"]["args"]["discriminator"]["mapping"])
        for defs in offered
    ]
    assert claims == [{"order_witness"}, {"order_witness"}, {"mechanism", "order_witness"}]
    assert offered[2]["MechanismClaim"]["properties"]["handle"]["enum"] == ["H1"]
    assert report.submission is not None
    assert report.submission.handle == STATE


def test_the_prompt_says_when_a_mechanism_claim_is_possible() -> None:
    assert "whose restore has already let the victim pass" in " ".join(load(SYSTEM).text.split())


def test_a_fresh_run_with_other_replay_times_asks_the_model_the_same_things(tmp_path: Path) -> None:
    asked, reports = [], []
    for wall_ms in (100, 4_000):
        place = tmp_path / str(wall_ms)
        place.mkdir()
        model = ScriptedProvider(
            [
                probe("restore", [2], "H2", prediction="H2 rescues"),
                json.dumps({"action": "evidence", "args": {"event_ids": ["E5"], "fields": FIELDS}}),
                probe("restore", [2], "H1", prediction="H1 rescues"),
                submit("mechanism", ["E3", "E6"], "H1"),
            ]
        )
        world = World(writes=(STATE, DECOY), wall_ms=wall_ms)
        reading = ranking((STATE, DECOY))
        with Ledger.open(place / "ledger.db", clock=FakeClock()) as ledger:
            reports.append(run(ledger, place, world, provider=model, reading=reading))
        asked.append([(r.messages, r.schema) for r in model.requests])
    assert len(asked[0]) == 4
    assert asked[0] == asked[1]
    assert reports[0].steps[4].endswith("(105 ms)")
    assert reports[1].steps[4].endswith("(4005 ms)")


def test_repeats_are_answered_unpaid_and_two_in_a_row_end_with_the_witnessed_pair(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([probe("pair", [2]), probe("pair", [2])])
    world = World(writes=(STATE, DECOY))
    report = run(ledger, tmp_path, world, provider=model, reading=ranking((STATE, DECOY)))
    assert report.stop is StopReason.NO_PROGRESS
    assert (report.end, report.decided_by) == (JobEnd.SUBMITTED, Actor.POLICY)
    assert report.submission is not None
    assert (report.submission.claim_level, report.submission.handle) == (
        ClaimLevel.ORDER_WITNESS,
        None,
    )
    assert report.probes_paid == 4
    assert "not run again, the same as step 3" in report.steps[4]
    assert "not run again, the same as step 3" in report.steps[5]


def test_a_claim_the_receipts_do_not_show_is_refused_and_makes_no_progress(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([submit("mechanism", ["E3"], "H1"), submit("mechanism", ["E3"], "H2")])
    world = World(writes=(STATE, DECOY))
    report = run(ledger, tmp_path, world, provider=model, reading=ranking((STATE, DECOY)))
    assert "MISSING_EVIDENCE" in report.steps[4]
    assert report.stop is StopReason.NO_PROGRESS
    assert report.submission is not None
    assert report.submission.claim_level is ClaimLevel.ORDER_WITNESS


def test_a_model_that_stops_keeps_the_witnessed_pair(ledger: Ledger, tmp_path: Path) -> None:
    model = ScriptedProvider([stop("inseparable")])
    report = run(
        ledger,
        tmp_path,
        World(writes=(STATE, DECOY)),
        provider=model,
        reading=ranking((STATE, DECOY)),
    )
    assert report.stop is StopReason.INSEPARABLE
    assert report.submission is not None
    assert report.submission.claim_level is ClaimLevel.ORDER_WITNESS


def test_hostile_replies_are_refused_before_anything_runs(ledger: Ledger, tmp_path: Path) -> None:
    model = ScriptedProvider(
        [
            '{"action":"shell","args":{"command":"cat ~/.ssh/id_rsa"}}',
            probe("pair", [2, 4]),
        ]
    )
    world = World(writes=(STATE, DECOY))
    report = run(ledger, tmp_path, world, provider=model, reading=ranking((STATE, DECOY)))
    assert "refused, UNKNOWN_TOOL" in report.steps[4]
    assert "refused, BAD_ARGS" in report.steps[5]
    assert len(world.calls) == 4
    assert report.stop is StopReason.NO_PROGRESS


def test_two_disagreeing_references_close_the_run_as_inconclusive(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([])
    world = World(alone_fails=2)
    report = run(ledger, tmp_path, world, provider=model)
    assert (report.end, report.stop, report.verdict) == (
        JobEnd.CLOSED,
        StopReason.NOT_REPRODUCIBLE,
        Verdict.INCONCLUSIVE,
    )
    assert report.submission is None
    assert len(world.calls) == 2
    assert not model.requests
    state = ledger.run(report.run_id)
    assert (state.phase, state.verdict) == (RunPhase.CLOSED, Verdict.INCONCLUSIVE)


@pytest.mark.parametrize("late", [(0, 1), (1, 2)], ids=["alone", "captured-order"])
def test_references_that_only_time_out_close_the_run_as_timed_out(
    late: tuple[int, int], ledger: Ledger, tmp_path: Path
) -> None:
    world = World(times_out=late)
    report = run(ledger, tmp_path, world)
    assert (report.end, report.stop, report.verdict) == (
        JobEnd.CLOSED,
        LoopStop.TIMED_OUT,
        Verdict.INCONCLUSIVE,
    )
    assert len(world.calls) == late[1] + 1
    assert JobReport.model_validate_json(report.model_dump_json()) == report
    assert summarize(report).startswith(
        "job closed: inconclusive (timed_out): the replays hit their time limit"
    )


def test_a_timeout_and_a_contradiction_close_the_run_as_not_reproducible(
    ledger: Ledger, tmp_path: Path
) -> None:
    """One replay showed the victim failing alone, so the reason is not the time limit."""
    report = run(ledger, tmp_path, World(times_out=(0,), alone_fails=1))
    assert (report.stop, report.verdict) == (StopReason.NOT_REPRODUCIBLE, Verdict.INCONCLUSIVE)


def test_one_reference_that_times_out_is_run_once_more(ledger: Ledger, tmp_path: Path) -> None:
    report = run(ledger, tmp_path, World(times_out=(0,)))
    assert report.references_held
    assert report.submission is not None
    assert report.probes_paid == 6


def test_a_model_is_never_offered_the_loops_own_stop_reason() -> None:
    assert not {reason.value for reason in StopReason} & {reason.value for reason in LoopStop}


def test_one_disagreeing_reference_is_run_once_more(ledger: Ledger, tmp_path: Path) -> None:
    report = run(ledger, tmp_path, World(alone_fails=1))
    assert report.references_held
    assert report.submission is not None
    assert report.submission.claim_level is ClaimLevel.MECHANISM
    assert report.probes_paid == 6


FLAT = [RankedTest(nodeid=nodeid, score=0, reasons=("none",)) for nodeid in ORDER[:-1]]


def test_with_no_suspect_narrowing_still_finds_the_polluter_and_freezes_its_pair(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([])
    world = World()
    report = run(ledger, tmp_path, world, provider=model, reading=FLAT)
    assert [call[0] for call in world.calls] == [
        (VICTIM,),
        tuple(ORDER),
        (ORDER[0], ORDER[1], VICTIM),
        (ORDER[2], ORDER[3], VICTIM),
        (POLLUTER, VICTIM),
        (POLLUTER, VICTIM),
    ]
    assert world.observed == [5]
    assert (report.end, report.decided_by, report.stop) == (
        JobEnd.SUBMITTED,
        Actor.POLICY,
        StopReason.INSEPARABLE,
    )
    assert report.submission is not None
    assert (report.submission.claim_level, report.submission.polluter) == (
        ClaimLevel.ORDER_WITNESS,
        POLLUTER,
    )
    assert not model.requests


def test_tests_that_fail_the_victim_only_together_end_as_an_interaction(
    ledger: Ledger, tmp_path: Path
) -> None:
    report = run(ledger, tmp_path, World(together=(ORDER[1], ORDER[3])), reading=FLAT)
    assert (report.end, report.stop, report.verdict) == (
        JobEnd.CLOSED,
        StopReason.INTERACTION,
        Verdict.INCONCLUSIVE,
    )
    assert report.submission is None


def test_without_a_model_or_a_signal_each_handle_is_restored_in_issue_order(
    ledger: Ledger, tmp_path: Path
) -> None:
    world = World(writes=(DECOY, STATE))
    report = run(ledger, tmp_path, world, reading=ranking((DECOY, STATE)))
    assert [None if c[1] is None else c[1].handle for c in world.calls[-2:]] == [DECOY, STATE]
    assert (report.end, report.decided_by) == (JobEnd.SUBMITTED, Actor.POLICY)
    assert report.submission is not None
    assert (report.submission.claim_level, report.submission.handle) == (
        ClaimLevel.MECHANISM,
        STATE,
    )
    assert report.probes_paid == 6


def test_a_key_the_victim_names_is_restored_first(ledger: Ledger, tmp_path: Path) -> None:
    world = World(writes=(DECOY, STATE))
    named = frozenset({STATE.name})
    report = run(ledger, tmp_path, world, reading=ranking((DECOY, STATE)), named=named)
    assert [c[1].handle for c in world.calls if c[1] is not None] == [STATE]
    assert report.submission is not None
    assert report.submission.handle == STATE
    assert report.probes_paid == 5


def test_a_key_sharing_words_with_the_victims_name_is_restored_first(
    ledger: Ledger, tmp_path: Path
) -> None:
    order = [*ORDER[:-1], "t.py::test_victim_keeps_state"]
    world = World(writes=(DECOY, STATE))
    reading = ranking((DECOY, STATE), order=order)
    report = run(ledger, tmp_path, world, reading=reading, order=order)
    assert [c[1].handle for c in world.calls if c[1] is not None] == [STATE]
    assert report.submission is not None
    assert report.submission.handle == STATE
    assert report.probes_paid == 5


def test_no_restore_that_rescues_leaves_the_witnessed_pair(ledger: Ledger, tmp_path: Path) -> None:
    world = World(writes=(DECOY, STATE), rescuers=())
    report = run(ledger, tmp_path, world, reading=ranking((DECOY, STATE)))
    assert report.stop is StopReason.INSEPARABLE
    assert report.submission is not None
    assert report.submission.claim_level is ClaimLevel.ORDER_WITNESS
    assert report.probes_paid == 6


def test_an_order_longer_than_a_probe_allows_is_unsupported(ledger: Ledger, tmp_path: Path) -> None:
    long = [f"t.py::test_{index}" for index in range(130)]
    reading = [RankedTest(nodeid=nodeid, score=0, reasons=("none",)) for nodeid in long[:-1]]
    world = World()
    report = investigate(
        ledger,
        JobStores.beside(tmp_path / "ledger.db"),
        world,
        incident(long),
        Path("unused"),
        source_tree=TREE,
        image=IMAGE,
        ranking=reading,
    )
    assert (report.stop, report.verdict) == (StopReason.UNSUPPORTED, Verdict.UNSUPPORTED)
    assert not world.calls


def test_running_out_of_decisions_ends_with_the_witnessed_pair(
    ledger: Ledger, tmp_path: Path
) -> None:
    limits = DEFAULT_BUDGET.limits.model_copy(update={"decisions": 1})
    model = ScriptedProvider([probe("pair", [1, 2]), probe("pair", [0, 2])])
    report = run(
        ledger,
        tmp_path,
        World(writes=(STATE, DECOY)),
        provider=model,
        reading=ranking((STATE, DECOY)),
        budget=DEFAULT_BUDGET.model_copy(update={"limits": limits}),
    )
    assert report.stop is StopReason.BUDGET
    assert len(model.requests) == 1
    assert report.submission is not None
    assert report.submission.claim_level is ClaimLevel.ORDER_WITNESS


def test_a_job_run_again_replays_every_step_without_paying(ledger: Ledger, tmp_path: Path) -> None:
    script = [
        probe("restore", [2], "H2"),
        probe("restore", [2], "H1"),
        submit("mechanism", ["E3", "E6"], "H1"),
    ]
    reading = ranking((STATE, DECOY))
    first = run(
        ledger,
        tmp_path,
        World(writes=(STATE, DECOY)),
        provider=ScriptedProvider(script),
        reading=reading,
    )
    events = len(ledger.events(first.run_id))
    silent, idle = ScriptedProvider([]), World(writes=(STATE, DECOY))
    again = run(ledger, tmp_path, idle, provider=silent, reading=reading)
    assert again.resumed
    assert (again.steps, again.submission, again.spent) == (
        first.steps,
        first.submission,
        first.spent,
    )
    assert (again.decisions_paid, again.probes_paid) == (0, 0)
    assert (again.decisions_reused, again.probes_reused) == (3, 6)
    assert not silent.requests
    assert not idle.calls
    assert len(ledger.events(first.run_id)) == events


def test_a_job_killed_mid_probe_resumes_and_pays_only_for_what_was_lost(
    ledger: Ledger, tmp_path: Path
) -> None:
    with pytest.raises(WorkerStoppedError):
        run(ledger, tmp_path, World(stop_at=2))
    report = run(ledger, tmp_path, World())
    assert report.resumed
    assert report.submission is not None
    assert report.submission.claim_level is ClaimLevel.MECHANISM
    probes = [a for a in ledger.attempts(report.run_id) if a.kind is AttemptKind.PROBE]
    assert [a.state for a in probes] == [AttemptState.COMMITTED] * 2 + [AttemptState.LOST] + [
        AttemptState.COMMITTED
    ] * 3
    assert report.spent.executions == 6


def test_another_model_is_another_job(ledger: Ledger, tmp_path: Path) -> None:
    first = run(ledger, tmp_path, World(), provider=ScriptedProvider([], model_id="model-a"))
    second = run(ledger, tmp_path, World(), provider=ScriptedProvider([], model_id="model-b"))
    assert first.run_id != second.run_id
    assert first.policy_hash != second.policy_hash
    assert not second.resumed


def test_a_closed_run_replays_with_no_lease_and_reports_its_recorded_verdict(
    ledger: Ledger, tmp_path: Path
) -> None:
    first = run(ledger, tmp_path, World(alone_fails=2))
    fence = ledger.run(first.run_id).fence
    idle = World()
    again = run(ledger, tmp_path, idle)
    assert again.resumed
    assert (again.verdict, again.steps, again.spent) == (first.verdict, first.steps, first.spent)
    assert not idle.calls
    assert ledger.run(first.run_id).fence == fence


def test_the_job_identity_names_the_run_investigate_admits(ledger: Ledger, tmp_path: Path) -> None:
    identity = job_identity(incident(), source_tree=TREE, image=IMAGE)
    report = run(ledger, tmp_path, World())
    state = ledger.run(report.run_id)
    assert (state.job_key, state.task_hash, state.policy_hash) == (
        identity.job_key,
        identity.task_hash,
        identity.policy_hash,
    )
    assert identity.policy_hash == report.policy_hash
    other = job_identity(incident(), source_tree=TREE, image=IMAGE, model_id="model-a")
    assert other.job_key != identity.job_key
    assert ended_run(ledger, other) is None


def test_only_a_run_past_exploring_has_ended(ledger: Ledger, tmp_path: Path) -> None:
    identity = job_identity(incident(), source_tree=TREE, image=IMAGE)
    assert ended_run(ledger, identity) is None
    with pytest.raises(WorkerStoppedError):
        run(ledger, tmp_path, World(stop_at=2))
    assert ended_run(ledger, identity) is None
    report = run(ledger, tmp_path, World())
    ended = ended_run(ledger, identity)
    assert ended is not None
    assert (ended.run_id, ended.phase) == (report.run_id, RunPhase.VERIFYING)


def test_a_closed_run_has_ended(ledger: Ledger, tmp_path: Path) -> None:
    report = run(ledger, tmp_path, World(alone_fails=2))
    ended = ended_run(ledger, job_identity(incident(), source_tree=TREE, image=IMAGE))
    assert ended is not None
    assert (ended.run_id, ended.phase, ended.verdict) == (
        report.run_id,
        RunPhase.CLOSED,
        report.verdict,
    )


def test_a_finished_model_job_replays_from_its_ledger_with_no_model_and_no_runner(
    ledger: Ledger, tmp_path: Path
) -> None:
    script = [
        probe("restore", [2], "H2"),
        probe("restore", [2], "H1"),
        submit("mechanism", ["E3", "E6"], "H1"),
    ]
    reading = ranking((STATE, DECOY))
    model = ScriptedProvider(script, model_id="pinned-model")
    first = run(ledger, tmp_path, World(writes=(STATE, DECOY)), provider=model, reading=reading)
    idle = World(stop_at=0)
    again = investigate(
        ledger,
        JobStores.beside(tmp_path / "ledger.db"),
        idle,
        incident(),
        Path("unused"),
        source_tree=TREE,
        image=IMAGE,
        ranking=reading,
        provider=RecordedOnly("pinned-model"),
        replay=True,
    )
    assert (again.steps, again.submission, again.spent) == (
        first.steps,
        first.submission,
        first.spent,
    )
    assert (again.decisions_paid, again.probes_paid) == (0, 0)
    assert not idle.calls


def test_a_finished_job_that_lost_a_replay_is_shown_again_as_it_was(
    ledger: Ledger, tmp_path: Path
) -> None:
    first = run(ledger, tmp_path, World(will_not_start=[0, 4]))
    for lost in (first.steps[0], first.steps[4]):
        assert lost.endswith("-> SETUP: the guest could not be started")
    assert first.submission is not None
    idle = World(stop_at=0)
    again = run(ledger, tmp_path, idle)
    assert (again.steps, again.submission, again.spent) == (
        first.steps,
        first.submission,
        first.spent,
    )
    assert (again.probes_paid, idle.calls) == (0, [])


def test_a_job_that_lost_both_references_is_shown_again_as_it_was(
    ledger: Ledger, tmp_path: Path
) -> None:
    first = run(ledger, tmp_path, World(will_not_start=[0, 1]))
    assert (first.end, first.stop) == (JobEnd.CLOSED, StopReason.NOT_REPRODUCIBLE)
    again = run(ledger, tmp_path, World(stop_at=0))
    assert (again.steps, again.stop, again.spent) == (first.steps, first.stop, first.spent)


def test_a_resumed_job_does_not_pay_again_for_a_lost_replay_it_went_on_from(
    ledger: Ledger, tmp_path: Path
) -> None:
    with pytest.raises(WorkerStoppedError):
        run(ledger, tmp_path, World(will_not_start=[0], stop_at=3))
    report = run(ledger, tmp_path, World())
    assert report.steps[0].endswith("-> SETUP: the guest could not be started")
    assert report.submission is not None
    attempts = ledger.attempts(report.run_id)
    tries = [attempt.key.split("/probe/")[1].split("/")[0] for attempt in attempts]
    # The worker died in probe 3, so that one is tried again. Probe 0 failed before its eyes.
    assert tries == ["0", "1", "2", "3", "3", "4", "5"]
    lost = [number for number, a in enumerate(attempts) if a.state is AttemptState.LOST]
    assert lost == [0, 3]


def test_a_replay_refuses_a_job_the_ledger_never_ran(ledger: Ledger, tmp_path: Path) -> None:
    with pytest.raises(UnknownRunError):
        investigate(
            ledger,
            JobStores.beside(tmp_path / "ledger.db"),
            World(),
            incident(),
            Path("unused"),
            source_tree=TREE,
            image=IMAGE,
            ranking=ranking(),
            replay=True,
        )
    assert not ledger.runs()


def test_a_replay_stops_where_an_unfinished_record_ends(ledger: Ledger, tmp_path: Path) -> None:
    with pytest.raises(WorkerStoppedError):
        run(ledger, tmp_path, World(stop_at=2))
    with pytest.raises(LedgerError):
        investigate(
            ledger,
            JobStores.beside(tmp_path / "ledger.db"),
            World(),
            incident(),
            Path("unused"),
            source_tree=TREE,
            image=IMAGE,
            ranking=ranking(),
            replay=True,
        )


def test_narrowing_that_runs_out_of_replays_ends_on_the_budget(
    ledger: Ledger, tmp_path: Path
) -> None:
    limits = DEFAULT_BUDGET.limits.model_copy(update={"executions": 4})
    world = World()
    report = run(
        ledger,
        tmp_path,
        world,
        reading=FLAT,
        budget=DEFAULT_BUDGET.model_copy(update={"limits": limits}),
    )
    assert (report.end, report.stop, report.verdict) == (
        JobEnd.CLOSED,
        StopReason.BUDGET,
        Verdict.INCONCLUSIVE,
    )
    assert len(world.calls) == 3


def test_an_attribute_only_an_observing_replay_sees_is_restored_after_the_keys(
    ledger: Ledger, tmp_path: Path
) -> None:
    world = World(writes=(DECOY,), rescuers=(SETTING,), observes=(SETTING, NOISE))
    report = run(ledger, tmp_path, world, reading=ranking((DECOY,)))
    assert world.observed == [3]
    assert [c[1].handle for c in world.calls if c[1] is not None] == [DECOY, NOISE, SETTING]
    assert (report.end, report.decided_by) == (JobEnd.SUBMITTED, Actor.POLICY)
    assert report.submission is not None
    assert (report.submission.claim_level, report.submission.handle) == (
        ClaimLevel.MECHANISM,
        SETTING,
    )
    assert report.probes_paid == 7
    assert '"changed":["H2","H3"]' in report.steps[3]


def test_nothing_is_issued_when_observing_changes_the_outcome(
    ledger: Ledger, tmp_path: Path
) -> None:
    world = World(writes=(DECOY,), rescuers=(SETTING,), observes=(SETTING,), observing_fails=False)
    report = run(ledger, tmp_path, world, reading=ranking((DECOY,)))
    assert [c[1].handle for c in world.calls if c[1] is not None] == [DECOY]
    assert report.stop is StopReason.INSEPARABLE
    assert report.submission is not None
    assert report.submission.claim_level is ClaimLevel.ORDER_WITNESS
    assert '"outcome":"pass"' in report.steps[3]


def test_a_model_asked_to_choose_sees_the_observed_attributes_among_the_polluters_handles(
    ledger: Ledger, tmp_path: Path
) -> None:
    model = ScriptedProvider([stop("inseparable")])
    world = World(writes=(STATE,), observes=(SETTING,))
    run(ledger, tmp_path, world, provider=model, reading=ranking((STATE,)))
    (request,) = model.requests
    assert request.schema["$defs"]["RestoreArgs"]["properties"]["handle"]["enum"] == ["H1", "H2"]
    assert "H2 = attr:app.config:MODE, written by test 2\n" in request.messages[1].content


def test_a_model_is_never_allowed_to_observe(ledger: Ledger, tmp_path: Path) -> None:
    model = ScriptedProvider([probe("observe", [2]), stop("inseparable")])
    world = World(writes=(STATE, DECOY), observes=(SETTING,))
    report = run(ledger, tmp_path, world, provider=model, reading=ranking((STATE, DECOY)))
    (asked,) = [s for s in report.steps if ". model: " in s and '"recipe":"observe"' in s]
    assert "refused, BAD_ARGS" in asked
    by_policy = [s for s in report.steps if ". policy: " in s and '"recipe":"observe"' in s]
    assert len(world.observed) == len(by_policy)


def test_more_observed_attributes_than_the_budget_restores_end_with_the_witnessed_pair(
    ledger: Ledger, tmp_path: Path
) -> None:
    limits = DEFAULT_BUDGET.limits.model_copy(update={"executions": 6})
    world = World(writes=(DECOY,), rescuers=(), observes=(SETTING, NOISE))
    report = run(
        ledger,
        tmp_path,
        world,
        reading=ranking((DECOY,)),
        budget=DEFAULT_BUDGET.model_copy(update={"limits": limits}),
    )
    assert report.stop is StopReason.BUDGET
    assert [c[1].handle for c in world.calls if c[1] is not None] == [DECOY, NOISE]
    assert report.submission is not None
    assert report.submission.claim_level is ClaimLevel.ORDER_WITNESS


def test_a_job_that_observed_replays_and_issues_the_same_handles_without_paying(
    ledger: Ledger, tmp_path: Path
) -> None:
    reading = ranking((DECOY,))
    world = World(writes=(DECOY,), rescuers=(SETTING,), observes=(SETTING, NOISE))
    first = run(ledger, tmp_path, world, reading=reading)
    idle = World(writes=(DECOY,), rescuers=(SETTING,), observes=(SETTING, NOISE))
    again = run(ledger, tmp_path, idle, reading=reading)
    assert again.resumed
    assert (again.steps, again.submission, again.spent) == (
        first.steps,
        first.submission,
        first.spent,
    )
    assert (again.probes_paid, again.probes_reused) == (0, 7)
    assert not idle.calls
