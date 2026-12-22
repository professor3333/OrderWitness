"""A traced job: every part timed in one trace, nothing of the project in it, and no change made."""

from pathlib import Path
from typing import Any

from orderwitness.controller.job import JobReport, JobStores, investigate
from orderwitness.ledger.store import Ledger
from orderwitness.providers.recorded import RecordedOnly
from orderwitness.providers.scripted import ScriptedProvider
from orderwitness.telemetry.export import CONTROLLER, tracing
from tests.unit.controller.test_job import probe, submit
from tests.unit.controller.world import (
    DECOY,
    IMAGE,
    POLLUTER,
    STATE,
    TREE,
    VICTIM,
    World,
    incident,
    ranking,
)
from tests.unit.ledger.helpers import FakeClock
from tests.unit.telemetry.test_export import read, values

PREDICTION = "restoring H2 rescues the victim"


def two_key_job(directory: Path, *, replay: bool = False) -> JobReport:
    """The job where the model chooses between two keys: decisions, tools and replays."""
    replies = [
        probe("restore", [2], "H2", prediction=PREDICTION),
        probe("restore", [2], "H1", prediction="restoring H1 rescues the victim"),
        submit("mechanism", ["E3", "E6"], "H1"),
    ]
    model = RecordedOnly(ScriptedProvider([]).model_id) if replay else ScriptedProvider(replies)
    with Ledger.open(directory / "ledger.db", clock=FakeClock()) as ledger:
        return investigate(
            ledger,
            JobStores.beside(directory / "ledger.db"),
            World(writes=(STATE, DECOY)),
            incident(),
            Path("unused"),
            source_tree=TREE,
            image=IMAGE,
            ranking=ranking((STATE, DECOY)),
            provider=model,
            replay=replay,
        )


def by_name(spans: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    named: dict[str, list[dict[str, Any]]] = {}
    for span in spans:
        named.setdefault(span["name"], []).append(span)
    return named


def test_a_traced_job_times_every_part_in_one_trace(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER):
        report = two_key_job(tmp_path)

    spans = read(path)
    named = by_name(spans)
    ids = {span["spanId"]: span for span in spans}
    (job,) = named["ow.job"]
    assert "parentSpanId" not in job
    assert {span["traceId"] for span in spans} == {job["traceId"]}
    described = values(job["attributes"])
    assert described["ow.run_id"] == report.run_id
    assert described["ow.policy_hash"] == report.policy_hash
    assert described["ow.model_id"] == report.model_id
    assert (described["ow.end"], described["ow.claim_level"]) == ("submitted", "mechanism")
    assert (described["ow.steps"], described["ow.resumed"]) == (len(report.steps), False)
    assert (described["ow.image"], described["ow.tree_sha256"]) == (IMAGE, TREE)

    tools = named["ow.tool"]
    assert len(tools) == len(report.steps)
    assert [values(t["attributes"])["ow.step"] for t in tools] == list(range(1, len(tools) + 1))
    assert {values(t["attributes"])["ow.actor"] for t in tools} == {"policy", "model"}
    replays = named["ow.replay"]
    assert len(replays) == report.probes_paid == 6
    assert all(ids[r["parentSpanId"]]["name"] == "ow.tool" for r in replays)
    assert not any(values(r["attributes"])["ow.reused"] for r in replays)

    decisions = named["ow.decision"]
    assert len(decisions) == report.decisions_paid == 3
    for decision in decisions:
        children = [s["name"] for s in spans if s.get("parentSpanId") == decision["spanId"]]
        assert children == ["ow.context_pack", "ow.model_request", "ow.validation"]
    actions = [values(v["attributes"])["ow.action"] for v in named["ow.validation"]]
    assert actions == ["probe", "probe", "submit"]
    request = values(named["ow.model_request"][0]["attributes"])
    assert (request["ow.reused"], request["ow.outcome"]) == (False, "replied")
    assert request["ow.input_tokens"] > 0

    transitions = [
        (values(e["attributes"])["ow.phase_before"], values(e["attributes"])["ow.phase_after"])
        for span in spans
        for e in span.get("events", [])
    ]
    assert transitions == [
        ("queued", "preparing"),
        ("preparing", "exploring"),
        ("exploring", "verifying"),
    ]
    assert not [s for s in spans if "ow.dropped_attributes" in values(s["attributes"])]


def test_a_trace_holds_nothing_of_the_project(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER):
        two_key_job(tmp_path)
    text = path.read_text()
    for named in (POLLUTER, VICTIM, STATE.name, DECOY.name, PREDICTION, "OW_STATE", "test_"):
        assert named not in text


def test_tracing_changes_nothing_the_job_does(tmp_path: Path) -> None:
    (tmp_path / "traced").mkdir()
    (tmp_path / "plain").mkdir()
    with tracing(tmp_path / "trace.jsonl", CONTROLLER):
        traced = two_key_job(tmp_path / "traced")
    plain = two_key_job(tmp_path / "plain")
    assert traced.run_id != plain.run_id
    unnamed = [r.model_dump_json().replace(r.run_id, "RUN") for r in (traced, plain)]
    assert unnamed[0] == unnamed[1]


def test_a_replayed_job_is_traced_as_answered_from_the_record(tmp_path: Path) -> None:
    two_key_job(tmp_path)
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER):
        two_key_job(tmp_path, replay=True)
    named = by_name(read(path))
    assert values(named["ow.job"][0]["attributes"])["ow.replay"] is True
    assert all(values(r["attributes"])["ow.reused"] for r in named["ow.replay"])
    assert all(values(r["attributes"])["ow.reused"] for r in named["ow.model_request"])
    assert len(named["ow.replay"]) == 6
