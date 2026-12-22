"""Policy 7: a model that may locate and read the tree's code while it chooses restores."""

import json
from pathlib import Path
from typing import Any

import pytest

from orderwitness.controller.job import (
    JobEnd,
    JobReport,
    JobStores,
    TreeChangedError,
    investigate,
    job_policy,
)
from orderwitness.controller.steps import Actor
from orderwitness.ledger.budget import DEFAULT_BUDGET
from orderwitness.ledger.records import AttemptKind
from orderwitness.ledger.store import Ledger
from orderwitness.prompts import READING_SYSTEM, READING_TASK, SYSTEM, TASK, load
from orderwitness.providers.scripted import ScriptedProvider
from orderwitness.tools.actions import StopReason
from orderwitness.tree import tree_digest
from tests.unit.controller.test_job import probe, submit
from tests.unit.controller.world import DECOY, IMAGE, STATE, World, incident, ranking

SUITE = """import os


def test_a():
    pass


def test_b():
    pass


def test_polluter():
    os.environ["OW_STATE"] = "1"
    os.environ["OW_DECOY"] = "1"


def test_c():
    pass


def test_victim():
    assert os.environ.get("OW_STATE") is None
"""


def locate(query: str, kind: str) -> str:
    args = {"query": query, "kind": kind, "limit": 8}
    return json.dumps({"action": "locate", "args": args})


def read(span: str, offset: int = 0) -> str:
    args = {"span_id": span, "offset": offset, "lines": 50}
    return json.dumps({"action": "read", "args": args})


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "t.py").write_text(SUITE)
    return root


def run(
    ledger: Ledger,
    project: Path,
    model: ScriptedProvider | None,
    *,
    reads_code: bool = True,
    replay: bool = False,
    tree: str | None = None,
) -> JobReport:
    return investigate(
        ledger,
        JobStores.beside(project.parent / "ledger.db"),
        World(writes=(STATE, DECOY)),
        incident(),
        project,
        source_tree=tree or tree_digest(project).sha256,
        image=IMAGE,
        ranking=ranking((STATE, DECOY)),
        provider=model,
        reads_code=reads_code,
        replay=replay,
    )


def actions(request: Any) -> set[str]:
    return set(request.schema["discriminator"]["mapping"])


def test_a_reading_model_finds_the_reader_reads_it_and_restores_the_key_it_reads(
    ledger: Ledger, project: Path
) -> None:
    model = ScriptedProvider(
        [
            locate("OW_STATE", "reader"),
            read("S1"),
            probe("restore", [2], "H1", prediction="the victim passes"),
            submit("mechanism", ["E3", "E5"], "H1"),
        ]
    )
    report = run(ledger, project, model)
    assert (report.end, report.decided_by) == (JobEnd.SUBMITTED, Actor.MODEL)
    assert report.submission is not None
    assert report.submission.handle == STATE
    assert (report.decisions_paid, report.probes_paid) == (4, 5)
    kinds = [attempt.kind for attempt in ledger.attempts(report.run_id)]
    assert kinds.count(AttemptKind.READ) == 2
    first, second, third, _ = model.requests
    assert "read" not in actions(first)
    assert {"locate", "read"} <= actions(second)
    assert first.schema["$defs"]["LocateArgs"]["properties"]["limit"]["maximum"] == 8
    assert second.schema["$defs"]["ReadArgs"]["properties"]["lines"]["maximum"] == 50
    assert '"edge":"reads env OW_STATE"' in second.messages[1].content
    shown = third.messages[1].content.split("numbered as in the file:\n", 1)[1]
    assert shown.startswith("step 6, S1: lines 21-22 of t.py test_victim\n21| def test_victim():\n")
    assert '22|     assert os.environ.get("OW_STATE") is None' in shown
    assert report.steps[5].endswith("-> S1: lines 21-22 of t.py test_victim")
    assert not any("os.environ" in step for step in report.steps)


def test_a_reading_job_replays_from_its_record_without_paying(
    ledger: Ledger, project: Path
) -> None:
    script = [locate("OW_STATE", "reader"), read("S1"), probe("restore", [2], "H1")]
    script.append(submit("mechanism", ["E3", "E5"], "H1"))
    first = run(ledger, project, ScriptedProvider(script))
    attempts = ledger.attempts(first.run_id)
    again = run(ledger, project, ScriptedProvider(script), replay=True)
    assert again.steps == first.steps
    assert ledger.attempts(first.run_id) == attempts


def test_a_repeated_read_is_answered_again_unpaid_and_makes_no_progress(
    ledger: Ledger, project: Path
) -> None:
    model = ScriptedProvider([locate("OW_STATE", "reader"), read("S1"), read("S1"), read("S1")])
    report = run(ledger, project, model)
    assert report.stop is StopReason.NO_PROGRESS
    repeated = "-> not run again, the same as step 6: S1: lines 21-22 of t.py test_victim"
    assert [step.endswith(repeated) for step in report.steps[5:8]] == [False, True, True]
    assert report.steps[8].startswith("9. policy: ")
    assert '"claim_level":"order_witness"' in report.steps[8]
    kinds = [attempt.kind for attempt in ledger.attempts(report.run_id)]
    assert kinds.count(AttemptKind.READ) == 2


def test_a_tree_that_is_not_the_jobs_is_refused_before_admission(
    ledger: Ledger, project: Path
) -> None:
    with pytest.raises(TreeChangedError, match="not the job's"):
        run(ledger, project, ScriptedProvider([]), tree="c" * 64)
    assert ledger.runs() == ()


def test_only_a_model_choosing_handles_reads_code(ledger: Ledger, project: Path) -> None:
    with pytest.raises(ValueError, match="only a model choosing"):
        run(ledger, project, None)


def test_a_job_that_does_not_read_is_offered_no_code_and_keeps_policy_6(
    ledger: Ledger, project: Path
) -> None:
    model = ScriptedProvider([probe("restore", [2], "H1"), submit("mechanism", ["E3", "E5"], "H1")])
    report = run(ledger, project, model, reads_code=False)
    assert all(not {"locate", "read"} & actions(request) for request in model.requests)
    assert "numbered as in the file" not in model.requests[0].messages[1].content
    policy_6 = job_policy(model.model_id, DEFAULT_BUDGET, load(SYSTEM), load(TASK))
    assert report.policy_hash == policy_6
    prompts = load(READING_SYSTEM), load(READING_TASK)
    reading = job_policy(model.model_id, DEFAULT_BUDGET, *prompts, reads_code=True)
    assert reading != policy_6
