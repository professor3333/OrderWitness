"""Published results must stay checkable: verdicts and bundles verify, names never collide."""

import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from orderwitness.bundle.manifest import load_bundle
from orderwitness.bundle.replay import ReplayReport, ReplayStatus
from orderwitness.bundle.review import Decision, disposition, read_reviews
from orderwitness.controller.job import JobReport, LoopStop, job_policy
from orderwitness.curation.ipflakies import ScreeningSample
from orderwitness.curation.screening import ScreeningStatus, read_records, summary
from orderwitness.curation.system_lock import parse_lock
from orderwitness.doctor import Diagnosis, Outcome
from orderwitness.evaluation import paired
from orderwitness.existing_tool import ToolOutcome, ToolReport
from orderwitness.ledger.budget import DEFAULT_BUDGET
from orderwitness.model_smoke import SmokeRecord
from orderwitness.models import Verdict
from orderwitness.models.candidate import Candidate
from orderwitness.models.enums import ProbeResult
from orderwitness.models.handle import StateHandle
from orderwitness.models.incident import IncidentManifest
from orderwitness.probe.confirm import ConfirmationReport
from orderwitness.probe.mechanism import MechanismReport
from orderwitness.probe.search import SearchReport, Strategy
from orderwitness.probe.witness import Recipe, WitnessReport
from orderwitness.prompts import READING_SYSTEM, READING_TASK, SYSTEM, TASK, load
from orderwitness.providers.pins import PINS
from orderwitness.publish.check import load_check
from orderwitness.sandbox.vm import SEALED, VmRun
from orderwitness.tools.actions import StopReason
from orderwitness.verifier.manifest import check_verdict
from orderwitness.verifier.signing import load_public_key

REPO = Path(__file__).resolve().parents[2]
SIGNED = REPO / "results" / "signed"
CANDIDATES = sorted(SIGNED.glob("*.candidate.json"))
EXPECTED_BY_ROLE = {"claim": Verdict.MECHANISM_SUPPORTED, "control": Verdict.ORDER_WITNESS_ONLY}


def test_every_candidate_has_exactly_one_verdict() -> None:
    verdicts = {p.name.removesuffix(".verdict.json") for p in SIGNED.glob("*.verdict.json")}
    assert {p.name.removesuffix(".candidate.json") for p in CANDIDATES} == verdicts
    assert CANDIDATES


@pytest.mark.parametrize("candidate_path", CANDIDATES, ids=lambda p: p.name.split(".")[0])
def test_published_verdict_is_authentic_and_matches_its_role(candidate_path: Path) -> None:
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    candidate = Candidate.model_validate_json(candidate_path.read_bytes())
    verdict_path = candidate_path.with_name(
        candidate_path.name.replace(".candidate.json", ".verdict.json")
    )
    statement = check_verdict(verdict_path.read_text(), public, candidate=candidate).statement
    role = next(role for role in EXPECTED_BY_ROLE if f"-{role}-" in candidate_path.name)
    assert statement.verdict is EXPECTED_BY_ROLE[role]
    # File names write an attribute handle's MODULE:QUALNAME colon as "-".
    label = candidate.handle.name.replace(":", "-")
    assert candidate_path.name.endswith(f"-{label}.candidate.json")


def test_no_two_tracked_files_differ_only_by_case() -> None:
    git = shutil.which("git")
    if git is None:
        pytest.skip("git is not installed")
    listed = subprocess.run([git, "ls-files", "-z"], cwd=REPO, capture_output=True, check=False)
    if listed.returncode != 0 or not listed.stdout:
        pytest.skip("not a git checkout")
    names = listed.stdout.decode().split("\0")
    counts = Counter(name.casefold() for name in names if name)
    assert [name for name, count in counts.items() if count > 1] == []


BUNDLES = sorted(p for p in (REPO / "results" / "bundles").iterdir() if p.is_dir())


def test_every_signed_verdict_has_a_bundle() -> None:
    assert [b.name for b in BUNDLES] == [p.name.removesuffix(".candidate.json") for p in CANDIDATES]


@pytest.mark.parametrize("bundle_dir", BUNDLES, ids=lambda p: p.name)
def test_published_bundle_loads_and_its_replay_reproduced(bundle_dir: Path) -> None:
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    bundle = load_bundle(bundle_dir / "manifest.json", trusted_key=public)
    signed_copy = SIGNED / f"{bundle_dir.name}.verdict.json"
    assert (bundle_dir / "verdict.json").read_bytes() == signed_copy.read_bytes()
    replay = ReplayReport.model_validate_json(
        bundle_dir.with_name(f"{bundle_dir.name}.replay.json").read_text()
    )
    assert replay.status is ReplayStatus.REPRODUCED
    assert replay.candidate_digest == bundle.signed.statement.candidate_digest
    assert replay.replayed_verdict is bundle.manifest.verdict


@pytest.mark.parametrize(
    "plain_path",
    sorted((REPO / "results" / "search").glob("*.json")),
    ids=lambda p: p.stem,
)
def test_published_searches_parse_and_ranked_never_costs_more(plain_path: Path) -> None:
    plain = SearchReport.model_validate_json(plain_path.read_text())
    ranked = SearchReport.model_validate_json(
        (REPO / "results" / "search-ranked" / plain_path.name).read_text()
    )
    assert plain.strategy is Strategy.DDMIN
    assert ranked.strategy is Strategy.RANKED
    assert ranked.polluter is not None
    assert ranked.polluter == plain.polluter
    assert len(ranked.probes) <= len(plain.probes)
    assert any(h.held for h in ranked.hypotheses)


SCREENING = REPO / "results" / "screening"


def test_the_published_screening_ledger_follows_its_sample() -> None:
    sample = ScreeningSample.model_validate_json((SCREENING / "sample.json").read_text())
    records = read_records(SCREENING / "records.jsonl")
    assert [r.position for r in records] == list(range(len(records)))
    for record in records:
        expected = sample.order[record.position]
        assert (record.url, record.revision) == (expected.url, expected.revision)
        assert {p.victim for p in record.pairs} <= {p.victim for p in expected.pairs}
    counts = {k: v for k, v in summary(sample, records).items() if v}
    assert counts == {
        "sampled": 155,
        "repositories": 154,
        "screened": 154,
        "duplicate": 1,
        "source_unavailable": 9,
        "unsupported_python": 14,
        "build_failed": 5,
        "collection_failed": 15,
        "pair_not_collected": 2,
        "victim_fails_alone": 3,
        "invalid_run": 11,
        "not_confirmed": 24,
        "reproduced": 71,
    }


def test_every_reproduced_repository_has_a_confirmed_incident() -> None:
    records = read_records(SCREENING / "records.jsonl")
    reproduced = {r.url for r in records if r.status is ScreeningStatus.REPRODUCED}
    incidents = {
        IncidentManifest.model_validate_json(p.read_text()).repository
        for p in (REPO / "benchmark" / "public").glob("*.json")
    }
    assert {url.rstrip("/") for url in reproduced} <= incidents
    for report in sorted((SCREENING / "confirmations").glob("*.json")):
        assert ConfirmationReport.model_validate_json(report.read_text()).confirmed


HELDOUT = REPO / "results" / "search-heldout"


HELDOUT_SEARCHES = sorted(HELDOUT.glob("*.ddmin.json"))


def _held_out_pair(plain_path: Path) -> tuple[SearchReport, SearchReport]:
    plain = SearchReport.model_validate_json(plain_path.read_text())
    ranked = SearchReport.model_validate_json(
        plain_path.with_name(plain_path.name.replace(".ddmin.", ".ranked.")).read_text()
    )
    return plain, ranked


def _witness_for(plain_path: Path, strategy: str, polluter: str) -> WitnessReport:
    # One witness when both strategies named the same polluter, else one per strategy.
    incident = plain_path.name.removesuffix(".ddmin.json")
    shared = HELDOUT / f"{incident}.witness.json"
    path = shared if shared.is_file() else HELDOUT / f"{incident}.witness-{strategy}.json"
    witness = WitnessReport.model_validate_json(path.read_text())
    assert witness.polluter == polluter
    return witness


@pytest.mark.parametrize("plain_path", HELDOUT_SEARCHES, ids=lambda p: p.name.split(".ddmin")[0])
def test_held_out_searches_name_witnessed_recorded_polluters(plain_path: Path) -> None:
    plain, ranked = _held_out_pair(plain_path)
    assert (plain.strategy, ranked.strategy) == (Strategy.DDMIN, Strategy.RANKED)
    incident = plain_path.name.removesuffix(".ddmin.json")
    manifest = IncidentManifest.model_validate_json(
        (REPO / "benchmark" / "public" / f"{incident}.json").read_text()
    )
    sample = ScreeningSample.model_validate_json((SCREENING / "sample.json").read_text())
    recorded = {
        polluter
        for repository in sample.order
        if repository.url.rstrip("/") == manifest.repository
        for pair in repository.pairs
        if pair.victim == manifest.victim
        for polluter in pair.polluters
    }
    for strategy, report in (("ddmin", plain), ("ranked", ranked)):
        assert report.victim == manifest.victim
        assert report.polluter is not None
        assert report.polluter in recorded
        assert _witness_for(plain_path, strategy, report.polluter).established


def test_held_out_ranked_search_tally_is_published_as_measured() -> None:
    # Fewer replays than plain narrowing is a win; a change to any published search changes this.
    tally: Counter[str] = Counter()
    for plain_path in HELDOUT_SEARCHES:
        plain, ranked = _held_out_pair(plain_path)
        difference = len(plain.probes) - len(ranked.probes)
        tally["win" if difference > 0 else "loss" if difference < 0 else "tie"] += 1
    assert tally == {"win": 8, "tie": 24, "loss": 1}


def test_the_held_out_single_key_check_stays_a_partial_verdict() -> None:
    report = MechanismReport.model_validate_json(
        (HELDOUT / "wcraas_common-env.verify-host.json").read_text()
    )
    assert report.verdict is Verdict.ORDER_WITNESS_ONLY
    assert report.holds(Recipe.TRANSFER)
    assert not report.holds(Recipe.RESTORE)


ATTR_HELDOUT = REPO / "results" / "attribute-handles" / "heldout"


def test_held_out_attribute_checks_match_what_was_declared() -> None:
    def report(name: str) -> MechanismReport:
        return MechanismReport.model_validate_json((ATTR_HELDOUT / name).read_text())

    for name in ("terrascan-failures.json-output", "pyMeterBus-debug.debug-flag"):
        assert report(f"{name}.verify.json").verdict is Verdict.MECHANISM_SUPPORTED
    near_miss = report("epsagon-python-disable.disable-patch-env.verify.json")
    assert near_miss.verdict is Verdict.ORDER_WITNESS_ONLY
    assert not near_miss.holds(Recipe.RESTORE)
    assert not near_miss.holds(Recipe.TRANSFER)
    outside = report("coinbase-commerce-python-resource-map.resource-map.verify.json")
    assert outside.verdict is Verdict.ORDER_WITNESS_ONLY
    for recipe in (Recipe.RESTORE, Recipe.TRANSFER):
        assert set(outside.results(recipe)) == {ProbeResult.INVALID}
    assert (ATTR_HELDOUT / "DECLARED.md").read_text().startswith("Declared 2026-12-08T03:04:15Z")


def test_the_fourth_batch_attribute_checks_match_what_was_declared() -> None:
    def report(name: str) -> MechanismReport:
        return MechanismReport.model_validate_json((ATTR_HELDOUT / name).read_text())

    claim = report("crom-auto-id.auto-id-type.verify.json")
    assert claim.verdict is Verdict.MECHANISM_SUPPORTED
    near_miss = report("crom-auto-id.auto-assign-id.verify.json")
    assert near_miss.verdict is Verdict.ORDER_WITNESS_ONLY
    assert not near_miss.holds(Recipe.RESTORE)
    assert not near_miss.holds(Recipe.TRANSFER)
    declared = (ATTR_HELDOUT / "DECLARED-batch-4.md").read_text()
    assert declared.startswith("Declared 2026-12-08T10:40:44Z")


def test_the_sixth_batch_environment_checks_match_what_was_declared() -> None:
    def report(name: str) -> MechanismReport:
        return MechanismReport.model_validate_json((ATTR_HELDOUT / name).read_text())

    assert report("clashogram-lang.lang.verify.json").verdict is Verdict.MECHANISM_SUPPORTED
    near_miss = report("clashogram-lang.language.verify.json")
    assert near_miss.verdict is Verdict.ORDER_WITNESS_ONLY
    assert not near_miss.holds(Recipe.RESTORE)
    assert not near_miss.holds(Recipe.TRANSFER)
    declared = (ATTR_HELDOUT / "DECLARED-batch-6.md").read_text()
    assert declared.startswith("Declared 2026-12-09T04:11:19Z")


def test_published_reproduction_runs_cover_published_bundles_and_name_no_one() -> None:
    # A run covers the bundles published when it ran; bundles added later appear in later runs.
    bundles = {p.name for p in (REPO / "results" / "bundles").iterdir() if p.is_dir()}
    for path in sorted((REPO / "results" / "reproduction").glob("*.json")):
        summary = json.loads(path.read_text())
        assert {b["bundle"] for b in summary["bundles"]} <= bundles
        assert summary["reproduced"] == sum(b["status"] == "reproduced" for b in summary["bundles"])
        assert set(summary["machine"]) == {"system", "machine", "python", "engine"}
        hosted = summary.get("hosted_run")
        if hosted is not None:
            assert hosted["run"].startswith(
                "https://github.com/professor3333/OrderWitness/actions/runs/"
            )
            assert len(hosted["commit"]) == 40


def test_each_published_doctor_record_belongs_to_a_run_and_found_nothing_failed() -> None:
    """A run's ow doctor checks sit beside its summary, under the same name (ADR 0048)."""
    runs = REPO / "results" / "reproduction"
    records = sorted((runs / "doctor").glob("*.json"))
    assert records
    for path in records:
        diagnosis = Diagnosis.model_validate_json(path.read_text())
        summary = json.loads((runs / path.name).read_text())
        assert diagnosis.version == summary["orderwitness"]
        assert not diagnosis.failed
        boundaries = [c for c in diagnosis.checks if c.name.startswith("boundary in ")]
        assert len(boundaries) == 2
        assert {c.outcome for c in boundaries} == {Outcome.OK}


JOB_LOOP = REPO / "results" / "job-loop"
JOB_LOOP_SEARCH = REPO / "results" / "job-loop-search"
JOB_LOOP_POLICY3 = REPO / "results" / "job-loop-policy3"
JOB_LOOP_HELDOUT = REPO / "results" / "job-loop-heldout"
JOB_LOOP_POLICY4 = REPO / "results" / "job-loop-policy4"
JOB_LOOP_POLICY4_HELDOUT = REPO / "results" / "job-loop-policy4-heldout"
JOB_LOOP_MODELS = REPO / "results" / "job-loop-models"
JOB_LOOP_POLICY5 = REPO / "results" / "job-loop-policy5"
JOB_LOOP_POLICY6 = REPO / "results" / "job-loop-policy6"
JOB_LOOP_POLICY7 = REPO / "results" / "job-loop-policy7"
JOB_LOOP_PLAIN = REPO / "results" / "job-loop-plain"
EXISTING_TOOL_DEV = REPO / "results" / "existing-tool-dev"
JOB_RESULTS = {
    # Mechanism, order-witness and closed jobs per arm, and the decisions each arm paid for.
    JOB_LOOP: ({"fixed": (2, 2, 9), "model": (2, 2, 9)}, {"fixed": 0, "model": 25}),
    JOB_LOOP_SEARCH: ({"fixed": (3, 10, 0), "model": (2, 11, 0)}, {"fixed": 0, "model": 6}),
    JOB_LOOP_POLICY3: ({"fixed": (3, 10, 0), "model": (2, 11, 0)}, {"fixed": 0, "model": 6}),
    JOB_LOOP_HELDOUT: ({"fixed": (1, 18, 0)}, {"fixed": 0}),
    JOB_LOOP_POLICY4: ({"fixed": (10, 22, 0)}, {"fixed": 0}),
    JOB_LOOP_POLICY4_HELDOUT: ({"fixed": (2, 2, 1)}, {"fixed": 0}),
    JOB_LOOP_MODELS: ({"1.5b": (7, 25, 0), "7b": (8, 22, 2)}, {"1.5b": 21, "7b": 52}),
    JOB_LOOP_POLICY5: (
        {
            "fixed": (4, 4, 0),
            "1.5b": (1, 7, 0),
            "1.5b-2": (0, 2, 0),
            "1.5b-3": (0, 2, 0),
            "7b": (1, 0, 1),
        },
        {"fixed": 0, "1.5b": 22, "1.5b-2": 5, "1.5b-3": 5, "7b": 4},
    ),
    JOB_LOOP_POLICY6: (
        {"fixed": (4, 4, 0), "1.5b": (1, 7, 0), "7b": (4, 3, 1)},
        {"fixed": 0, "1.5b": 15, "7b": 35},
    ),
    JOB_LOOP_PLAIN: ({"fixed": (12, 25, 0), "plain": (12, 25, 0)}, {"fixed": 0, "plain": 0}),
    JOB_LOOP_POLICY7: ({"1.5b-reads": (0, 8, 0)}, {"1.5b-reads": 14}),
}
SEARCHING = [JOB_LOOP_SEARCH, JOB_LOOP_POLICY3, JOB_LOOP_HELDOUT, JOB_LOOP_POLICY4]
"""The runs whose policy searches for the polluter first."""
REFUSED = {
    (JOB_LOOP_POLICY4, "ljson-delete"): Verdict.ORDER_WITNESS_ONLY,
    (JOB_LOOP_MODELS, "ljson-delete"): Verdict.ORDER_WITNESS_ONLY,
}
"""Job mechanism claims the verifier did not support, and the verdict it signed instead."""


def _jobs(results: Path) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = json.loads((results / "jobs.json").read_text())["jobs"]
    return jobs


def _job_report(results: Path, arm: str, incident: str) -> JobReport:
    return JobReport.model_validate_json((results / arm / f"{incident}.json").read_text())


def _ranked_polluter(incident: str) -> str:
    """The polluter the published ranked search narrowed this incident to."""
    path = HELDOUT / f"{incident}.ranked.json"
    if not path.is_file():
        path = REPO / "results" / "search-ranked" / f"{incident}.json"
    report = SearchReport.model_validate_json(path.read_text())
    assert report.polluter is not None
    return report.polluter


@pytest.mark.parametrize("results", list(JOB_RESULTS), ids=lambda p: p.name)
def test_the_job_loop_results_are_published_as_measured(results: Path) -> None:
    recipes = {
        (source["repository"].rstrip("/"), source["revision"]): source["tree"]["sha256"]
        for source in (json.loads(p.read_text()) for p in (REPO / "recipes").glob("*/source.json"))
    }
    tally: Counter[tuple[str, str]] = Counter()
    decisions: Counter[str] = Counter()
    for job in _jobs(results):
        report = _job_report(results, job["arm"], job["incident"])
        manifest = IncidentManifest.model_validate_json(
            (REPO / "benchmark" / "public" / f"{job['incident']}.json").read_text()
        )
        assert (report.run_id, report.policy_hash, report.model_id) == (
            job["run_id"],
            job["policy_hash"],
            job["model"],
        )
        assert job["source_tree"] == recipes[(manifest.repository.rstrip("/"), manifest.revision)]
        assert (job["exit"] == 0) is (report.submission is not None)
        if report.submission is not None:
            assert report.submission.victim == manifest.victim
        level = "closed" if report.submission is None else report.submission.claim_level.value
        tally[job["arm"], level] += 1
        decisions[job["arm"]] += report.spent.decisions
    claims, paid = JOB_RESULTS[results]
    for arm, expected in claims.items():
        levels = ("mechanism", "order_witness", "closed")
        assert tuple(tally[arm, level] for level in levels) == expected
    assert decisions == paid


@pytest.mark.parametrize("results", SEARCHING, ids=lambda p: p.name)
def test_the_searching_job_loop_narrows_to_the_ranked_search_polluter(results: Path) -> None:
    for job in _jobs(results):
        report = _job_report(results, job["arm"], job["incident"])
        assert report.submission is not None
        assert report.submission.polluter == _ranked_polluter(job["incident"])
        assert report.references_held


@pytest.mark.parametrize(
    "candidate_path",
    sorted(
        path for results in JOB_RESULTS for path in (results / "signed").glob("*.candidate.json")
    ),
    ids=lambda p: f"{p.parents[1].name}-{p.name.split('.')[0]}",
)
def test_the_job_loop_mechanism_claims_were_verified_and_signed(candidate_path: Path) -> None:
    results = candidate_path.parents[1]
    incident = candidate_path.name.removesuffix(".candidate.json")
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    candidate = Candidate.model_validate_json(candidate_path.read_bytes())
    verdict_path = candidate_path.with_name(
        candidate_path.name.replace(".candidate.json", ".verdict.json")
    )
    statement = check_verdict(verdict_path.read_text(), public, candidate=candidate).statement
    assert statement.verdict is REFUSED.get((results, incident), Verdict.MECHANISM_SUPPORTED)
    arm = "1.5b" if results == JOB_LOOP_MODELS else "fixed"
    report = _job_report(results, arm, incident)
    job = next(j for j in _jobs(results) if (j["arm"], j["incident"]) == (arm, incident))
    assert report.submission is not None
    assert (report.submission.polluter, report.submission.handle) == (
        candidate.polluter,
        candidate.handle,
    )
    assert (candidate.image, candidate.project_tree) == (job["image"], job["source_tree"])


@pytest.mark.parametrize("results", [*SEARCHING, JOB_LOOP_POLICY4_HELDOUT], ids=lambda p: p.name)
def test_every_mechanism_the_fixed_searching_policy_claimed_was_signed(results: Path) -> None:
    claimed = {
        job["incident"]
        for job in _jobs(results)
        if (report := _job_report(results, job["arm"], job["incident"])).submission
        and report.submission.handle is not None
        and job["arm"] == "fixed"
    }
    signed = {
        path.name.removesuffix(".candidate.json")
        for path in (results / "signed").glob("*.candidate.json")
    }
    assert claimed == signed


def test_policy_3_matched_the_outcomes_declared_before_its_run() -> None:
    """PREDICTED.md: the same claims as policy 2, and two jobs cheaper (86 replays to 83)."""
    cheaper = {"config-better-xdg-cache": 10, "wcraas_common-env": 6}
    for job in _jobs(JOB_LOOP_POLICY3):
        if job["arm"] != "fixed":
            continue
        before = _job_report(JOB_LOOP_SEARCH, "fixed", job["incident"])
        after = _job_report(JOB_LOOP_POLICY3, "fixed", job["incident"])
        assert before.submission is not None
        assert after.submission is not None
        assert (after.submission.polluter, after.submission.handle) == (
            before.submission.polluter,
            before.submission.handle,
        )
        assert after.probes_paid == cheaper.get(job["incident"], before.probes_paid)
    paid = [
        _job_report(JOB_LOOP_POLICY3, "fixed", j["incident"]).probes_paid
        for j in _jobs(JOB_LOOP_POLICY3)
        if j["arm"] == "fixed"
    ]
    assert sum(paid) == 83


def test_the_held_out_run_covers_exactly_the_declared_incidents_as_expected() -> None:
    """DECLARED.md: the 19 incidents of batches 3-6; one mechanism at most, clashogram's LANG."""
    declared = (JOB_LOOP_HELDOUT / "DECLARED.md").read_text(encoding="utf-8")
    listed = declared.split("`results/job-loop-policy3/`:\n\n", 1)[1].split("\n\n", 1)[0]
    names = {name.strip().rstrip(".") for name in listed.replace("\n", " ").split(",")}
    jobs = _jobs(JOB_LOOP_HELDOUT)
    assert {job["incident"] for job in jobs} == names
    assert len(names) == 19
    development = {job["incident"] for job in _jobs(JOB_LOOP_POLICY3)}
    assert not names & development
    mechanisms = {
        job["incident"]: report.submission.handle
        for job in jobs
        if (report := _job_report(JOB_LOOP_HELDOUT, "fixed", job["incident"])).submission
        and report.submission.handle is not None
    }
    assert mechanisms == {"clashogram-lang": StateHandle(kind="env", name="LANG")}


def test_policy_4_kept_policy_3s_polluters_and_claimed_what_its_restores_rescued() -> None:
    """DECLARED.md: policy 3's 32 incidents and polluters; claims change only by observing."""
    before = {
        job["incident"]: _job_report(results, "fixed", job["incident"])
        for results in (JOB_LOOP_POLICY3, JOB_LOOP_HELDOUT)
        for job in _jobs(results)
        if job["arm"] == "fixed"
    }
    jobs = _jobs(JOB_LOOP_POLICY4)
    assert len(jobs) == 32
    assert {job["incident"] for job in jobs} == set(before)
    attributes = {
        "chuda-verbose": "chuda.utils:DEFAULT_LOGGER_CONFIG",
        "crom-auto-id": "cromulent.model:factory.auto_id_type",
        "django-hug-camelcase": "djhug.settings:Settings._Settings__shared_state",
        "ljson-delete": "test.test_ljson_disk:data",
        "pyMeterBus-debug": "meterbus.globals:g.debug",
        "terrascan-failures": "terrascan.terrascan:jsonOutput",
    }
    # Replays beyond policy 3's: the observing replay, one per attribute restore, and metcli's
    # reference, which timed out once and was replayed.
    extra = {
        "chuda-verbose": 3,
        "cornice.ext.swagger-spec": 2,
        "crom-auto-id": 2,
        "django-hug-camelcase": 2,
        "epsagon-python-disable": 6,
        "ljson-delete": 2,
        "metcli-met-request": 2,
        "pyMeterBus-debug": 2,
        "terrascan-failures": 3,
        "vcdriver-config": 2,
        "webssh-maxconn": 7,
    }
    for job in jobs:
        incident = job["incident"]
        after = _job_report(JOB_LOOP_POLICY4, "fixed", incident)
        old = before[incident]
        assert after.submission is not None
        assert old.submission is not None
        assert after.submission.polluter == old.submission.polluter
        claimed = attributes.get(incident)
        expected = (
            old.submission.handle if claimed is None else StateHandle(kind="attr", name=claimed)
        )
        assert after.submission.handle == expected
        assert after.probes_paid == old.probes_paid + extra.get(incident, 1)
    assert (
        sum(_job_report(JOB_LOOP_POLICY4, "fixed", j["incident"]).probes_paid for j in jobs) == 247
    )


def test_policy_4_jobs_lost_to_an_expired_lease_are_reported_with_their_rerun() -> None:
    lost = json.loads((JOB_LOOP_POLICY4 / "lost.json").read_text())["lost"]
    rerun = {job["incident"] for job in _jobs(JOB_LOOP_POLICY4) if job["rerun"]}
    assert len(lost) == 6
    assert {entry["incident"] for entry in lost} == rerun
    for entry in lost:
        assert entry["exit"] == 2
        assert entry["message"].endswith("[STALE]")
        assert entry["stale_attempt"].startswith(f"{entry['run_id']}/probe/")


def test_policy_4_held_out_run_against_its_declaration() -> None:
    """DECLARED.md: batch 7's five incidents, the search's polluters, its replays plus observing."""
    declared = (JOB_LOOP_POLICY4_HELDOUT / "DECLARED.md").read_text(encoding="utf-8")
    listed = declared.split("screening positions 60\u201369:\n\n", 1)[1].split("\n\n", 1)[0]
    names = {name.strip().rstrip(".") for name in listed.split(",")}
    reports = {
        job["incident"]: _job_report(JOB_LOOP_POLICY4_HELDOUT, "fixed", job["incident"])
        for job in _jobs(JOB_LOOP_POLICY4_HELDOUT)
    }
    assert set(reports) == names
    assert len(names) == 5
    seen = {
        job["incident"]
        for results in (JOB_LOOP_POLICY3, JOB_LOOP_HELDOUT, JOB_LOOP_POLICY4)
        for job in _jobs(results)
    }
    assert not names & seen
    # sporco's two replays of its captured order hit the 15 s limit, and the job closed (#96).
    sporco = reports.pop("sporco-plot")
    assert sporco.submission is None
    assert not sporco.references_held
    assert sporco.stop is StopReason.NOT_REPRODUCIBLE
    assert [step for step in sporco.steps if "TIMEOUT" in step] == list(sporco.steps[1:])
    assert sporco.probes_paid == len(sporco.steps) == 3
    # Elsewhere: the search's polluter and replays, one observing replay, one per attribute restore.
    restores = {"engfmt-constants": 1, "policyuniverse-expand": 2}
    for incident, report in reports.items():
        search = SearchReport.model_validate_json((HELDOUT / f"{incident}.ranked.json").read_text())
        assert report.submission is not None
        assert report.submission.polluter == search.polluter
        assert report.references_held
        assert report.probes_paid == len(search.probes) + 1 + restores.get(incident, 0)
    mechanisms = {
        incident: report.submission.handle
        for incident, report in reports.items()
        if report.submission is not None and report.submission.handle is not None
    }
    assert mechanisms == {
        "engfmt-constants": StateHandle(kind="attr", name="engfmt:Spacer"),
        "policyuniverse-expand": StateHandle(
            kind="attr", name="policyuniverse.tests.test_expander_minimizer:EXPANDED_POLICY_1"
        ),
    }


def test_the_model_smoke_records_compare_the_two_models_on_the_same_asks() -> None:
    smoke = REPO / "results" / "model-smoke"
    records = {
        name: SmokeRecord.model_validate_json((smoke / f"{name}.json").read_text())
        for name in ("3-job-schema", "4-7b-job-schema", "5-1.5b-same-code")
    }
    small, large, again = (
        records["3-job-schema"],
        records["4-7b-job-schema"],
        records["5-1.5b-same-code"],
    )
    assert large.pin == PINS["qwen2.5-coder-7b-instruct"]
    assert again.pin == small.pin == PINS["qwen2.5-coder-1.5b-instruct"]
    assert large.model_id == PINS["qwen2.5-coder-7b-instruct"].model_id
    for record in records.values():
        assert record.summary.accepted == record.summary.decisions == 10
        assert record.summary.identical_cases == len(record.cases) == 5
    # Runs 4 and 5 asked the same prompts under the same schemas.
    assert [(c.prompt_sha256, c.schema_sha256) for c in large.cases] == [
        (c.prompt_sha256, c.schema_sha256) for c in again.cases
    ]
    # The 1.5B answered exactly as in run 3, under the newer schemas.
    assert [[a.reply for a in c.asks] for c in again.cases] == [
        [a.reply for a in c.asks] for c in small.cases
    ]


MODEL_STEP = re.compile(r"\d+\. model: (?P<decision>.*)", re.DOTALL)


def _model_steps(report: JobReport) -> list[dict[str, Any]]:
    """What the model asked for at each of its steps, and what came of it."""
    steps = []
    for line in report.steps:
        found = MODEL_STEP.fullmatch(line)
        if found is None:
            continue
        decision, end = json.JSONDecoder().raw_decode(found["decision"])
        args, rest = decision["args"], found["decision"][end:]
        step = {"action": decision["action"], "handle": args.get("handle")}
        if decision["action"] == "probe":
            outcome = re.search(r'"outcome":"(\w+)"', rest)
            step |= {"recipe": args["recipe"]}
        else:
            outcome = re.search(r"-> (\w+)", rest)
            step |= {"claim_level": args.get("claim_level")}
        steps.append(step | {"result": None if outcome is None else outcome[1]})
    return steps


def _claim(report: JobReport) -> tuple[str, str, StateHandle | None] | None:
    made = report.submission
    return None if made is None else (made.claim_level.value, made.polluter, made.handle)


def test_the_two_models_in_job_policy_4_against_their_declaration() -> None:
    """DECLARED.md: what the arms share with the fixed policy, and what neither could reach."""
    declared = (JOB_LOOP_MODELS / "DECLARED.md").read_text(encoding="utf-8")
    table = declared.split("## Which incidents reach a model", 1)[1].split("## Expected", 1)[0]
    asked = set(re.findall(r"^\| `([^`]+)` \|", table, re.MULTILINE))
    assert len(asked) == 8
    fixed = {
        job["incident"]: _job_report(JOB_LOOP_POLICY4, "fixed", job["incident"])
        for job in _jobs(JOB_LOOP_POLICY4)
    }
    arms: dict[str, dict[str, JobReport]] = {"1.5b": {}, "7b": {}}
    for job in _jobs(JOB_LOOP_MODELS):
        report = _job_report(JOB_LOOP_MODELS, job["arm"], job["incident"])
        arms[job["arm"]][job["incident"]] = report
        assert len(job.get("decision_ms", [])) == report.decisions_paid
    for reports in arms.values():
        assert set(reports) == set(fixed)
        assert {name for name, report in reports.items() if report.decisions_paid} == asked
    # 1. Elsewhere each arm repeats the fixed arm. With the 7B loaded, two jobs timed out instead.
    timed_out = {"parse_it-envvar", "scikit-hep-numpydataset"}
    for arm, lost in (("1.5b", set[str]()), ("7b", timed_out)):
        assert {
            name for name in set(fixed) - asked if _claim(arms[arm][name]) != _claim(fixed[name])
        } == lost
        for name in lost:
            report = arms[arm][name]
            assert report.stop is StopReason.NOT_REPRODUCIBLE
            assert sum("-> TIMEOUT: " in step for step in report.steps) == 2
        # metcli's fixed job had replayed a reference that timed out when its host woke.
        assert {
            name: fixed[name].probes_paid - arms[arm][name].probes_paid
            for name in set(fixed) - asked - lost
            if fixed[name].probes_paid != arms[arm][name].probes_paid
        } == {"metcli-met-request": 1}
    # 2 and 3. No arm claims a mechanism where no restore of the fixed arm rescued the victim.
    reachable = {"config-better-xdg-cache", "chuda-verbose", "terrascan-failures"}
    claimed = {
        arm: {name for name in asked if (found := _claim(reports[name])) and found[2] is not None}
        for arm, reports in arms.items()
    }
    # 4. The 1.5B claimed none of the three the fixed policy has; the 7B claimed all three.
    assert claimed == {"1.5b": {"ljson-delete"}, "7b": reachable}
    for name in reachable:
        assert _claim(arms["7b"][name]) == _claim(fixed[name])
    restores = {
        arm: sum(
            step["action"] == "probe" for name in asked for step in _model_steps(reports[name])
        )
        for arm, reports in arms.items()
    }
    assert restores == {"1.5b": 6, "7b": 37}


def test_the_rerun_of_the_small_model_repeats_its_lost_first_attempt_but_for_one_job() -> None:
    first = json.loads((JOB_LOOP_MODELS / "first-attempt.json").read_text())
    jobs = {job["incident"]: job for job in _jobs(JOB_LOOP_MODELS) if job["arm"] == "1.5b"}
    assert {job["incident"] for job in first["jobs"]} == set(jobs)
    changed = set()
    for before in first["jobs"]:
        report = _job_report(JOB_LOOP_MODELS, "1.5b", before["incident"])
        assert report.submission is not None
        assert report.model_id == first["model"]
        assert (
            report.submission.claim_level.value,
            report.decided_by,
            None if report.stop is None else report.stop.value,
        ) == (before["claim"], before["decided_by"], before["stop"])
        if _model_steps(report) != before.get("model_steps", []):
            changed.add(before["incident"])
    assert changed == {"terrascan-failures"}


def test_replay_times_alone_changed_first_decisions_of_the_small_model_only() -> None:
    record = json.loads((JOB_LOOP_MODELS / "replay-times.json").read_text())
    changed: dict[str, dict[str, int]] = {}
    for arm, model in zip(("1.5b", "7b"), record["models"], strict=True):
        assert model["model"] == next(j["model"] for j in _jobs(JOB_LOOP_MODELS) if j["arm"] == arm)
        changed[arm] = {}
        for case in model["cases"]:
            first = _model_steps(_job_report(JOB_LOOP_MODELS, arm, case["incident"]))[0]
            asked = first.get("recipe") or first["claim_level"]
            assert case["in_the_job"] == f"{first['action']} {asked} {first['handle']}"
            assert case["same_text_again"]
            choices = case["changed_durations"]
            assert sum(choices.values()) == model["variants"]
            if other := model["variants"] - choices.get(case["in_the_job"], 0):
                changed[arm][case["incident"]] = other
    assert changed == {"1.5b": {"terrascan-failures": 3, "epsagon-python-disable": 1}, "7b": {}}


def _untimed(step: str) -> str:
    """A report line without its replay time, which policy 5 moved out of the observation."""
    return re.sub(r" \(\d+ ms\)$", "", re.sub(r'"duration_ms":\d+,', "", step))


def test_policy_5_against_its_declaration() -> None:
    """DECLARED.md: an unchanged fixed policy, repeatable prompts, only the polluter's handles."""
    declared = (JOB_LOOP_POLICY5 / "DECLARED.md").read_text(encoding="utf-8")
    jobs = {(job["arm"], job["incident"]): job for job in _jobs(JOB_LOOP_POLICY5)}
    reports = {key: _job_report(JOB_LOOP_POLICY5, *key) for key in jobs}
    eight = {incident for arm, incident in jobs if arm == "fixed"}
    assert len(eight) == 8
    assert all(f"`{incident}`" in declared for incident in eight)
    assert {incident for arm, incident in jobs if arm == "1.5b"} == eight
    # 1. The fixed policy's choices are policy 4's. One replay that had timed out now finished.
    moved = []
    for incident in eight:
        now = reports["fixed", incident]
        before = _job_report(JOB_LOOP_POLICY4, "fixed", incident)
        assert _claim(now) == _claim(before)
        assert now.probes_paid == before.probes_paid
        for old, new in zip(before.steps, now.steps, strict=True):
            if _untimed(old) != _untimed(new):
                assert old.split(" -> ")[0] == new.split(" -> ")[0]
                moved.append((incident, "TIMEOUT" in old, '"outcome":"pass"' in new))
    assert moved == [("webssh-maxconn", True, True)]
    # 2. Three fresh runs send the same requests, get the same replies, and had no timeout.
    for incident in ("terrascan-failures", "epsagon-python-disable"):
        runs = [jobs[arm, incident] for arm in ("1.5b", "1.5b-2", "1.5b-3")]
        for key in ("requests", "replies"):
            assert runs[0][key] == runs[1][key] == runs[2][key]
        assert not any(
            "TIMEOUT" in step
            for arm in ("1.5b", "1.5b-2", "1.5b-3")
            for step in reports[arm, incident].steps
        )
    # 4. The 7B restored only the polluter's three keys on config-better; vcdriver never asked it.
    assert [step["handle"] for step in _model_steps(reports["7b", "config-better-xdg-cache"])] == [
        "H3",
        "H4",
        "H5",
        "H5",
    ]
    closed = reports["7b", "vcdriver-config"]
    assert (closed.stop, closed.decisions_paid) == (LoopStop.TIMED_OUT, 0)
    assert sum("-> TIMEOUT: " in step for step in closed.steps) == 2


def test_policy_5_offered_only_handles_of_the_polluter() -> None:
    jobs = {(job["arm"], job["incident"]): job for job in _jobs(JOB_LOOP_POLICY5)}
    offers = json.loads((JOB_LOOP_POLICY5 / "offers.json").read_text())["decisions"]
    asked: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for offer in offers:
        asked.setdefault((offer["arm"], offer["incident"]), []).append(offer)
    assert set(asked) == {key for key, job in jobs.items() if job.get("requests")}
    for key, decisions in asked.items():
        assert [offer["request"] for offer in decisions] == jobs[key]["requests"]
        steps = _model_steps(_job_report(JOB_LOOP_POLICY5, *key))
        tried: set[str] = set()
        for offer, step in zip(decisions, steps, strict=True):
            own = set(offer["polluter_handles"])
            assert set(offer["claim"]) == own
            assert set(offer["restore"]) == own - tried
            if step["action"] == "probe":
                assert step["handle"] in offer["restore"]
                tried.add(step["handle"])
            elif step["handle"] is not None:
                assert step["handle"] in offer["claim"]


def _already_judged(results: Path) -> Counter[Verdict]:
    """The verdicts signed in earlier runs on the mechanisms ``results`` claims again."""
    judged = {}
    for earlier in JOB_RESULTS:
        for path in (earlier / "signed").glob("*.candidate.json"):
            candidate = Candidate.model_validate_json(path.read_bytes())
            verdict = json.loads(
                path.with_name(path.name.replace(".candidate.", ".verdict.")).read_text()
            )["statement"]["verdict"]
            judged[
                candidate.incident.victim,
                candidate.polluter,
                candidate.handle,
                candidate.image,
                candidate.project_tree,
            ] = Verdict(verdict)
    found: Counter[Verdict] = Counter()
    for job in _jobs(results):
        made = _job_report(results, job["arm"], job["incident"]).submission
        if made is not None and made.handle is not None:
            key = (made.victim, made.polluter, made.handle, job["image"], job["source_tree"])
            found[judged[key]] += 1
    return found


def test_policies_5_and_6_claimed_only_mechanisms_the_verifier_had_already_judged() -> None:
    supported, refused = Verdict.MECHANISM_SUPPORTED, Verdict.ORDER_WITNESS_ONLY
    assert _already_judged(JOB_LOOP_POLICY5) == {supported: 4, refused: 2}
    assert _already_judged(JOB_LOOP_POLICY6) == {supported: 6, refused: 3}


def test_policy_6_against_its_declaration() -> None:
    """DECLARED.md: an unchanged fixed policy, no early claims, and the 7B's three mechanisms."""
    declared = (JOB_LOOP_POLICY6 / "DECLARED.md").read_text(encoding="utf-8")
    jobs = {(job["arm"], job["incident"]): job for job in _jobs(JOB_LOOP_POLICY6)}
    reports = {key: _job_report(JOB_LOOP_POLICY6, *key) for key in jobs}
    eight = {incident for arm, incident in jobs if arm == "fixed"}
    assert len(eight) == 8
    assert all(f"`{incident}`" in declared for incident in eight)
    assert set(jobs) == {(arm, incident) for arm in ("fixed", "1.5b", "7b") for incident in eight}
    # 1. The fixed policy's steps and claims are policy 5's, with nothing timed out.
    for incident in eight:
        now = reports["fixed", incident]
        before = _job_report(JOB_LOOP_POLICY5, "fixed", incident)
        assert (_claim(now), now.probes_paid) == (_claim(before), before.probes_paid)
        assert [_untimed(s) for s in now.steps] == [_untimed(s) for s in before.steps]
    # 3. The 1.5B spends fewer decisions than under policy 5.
    spent = sum(reports["1.5b", incident].decisions_paid for incident in eight)
    assert (spent, spent < 22) == (15, True)
    # 4. The 7B claims the three mechanisms it claimed under policy 4, and one more on ljson.
    claims = {
        incident: made.handle.name
        for incident in eight
        if (made := reports["7b", incident].submission) is not None and made.handle is not None
    }
    assert claims.pop("ljson-delete") == "test.data:data"
    assert claims == {
        "config-better-xdg-cache": "XDG_CACHE_HOME",
        "chuda-verbose": "chuda.utils:DEFAULT_LOGGER_CONFIG",
        "terrascan-failures": "terrascan.terrascan:jsonOutput",
    }
    closed = reports["7b", "vcdriver-config"]
    assert (closed.stop, closed.decisions_paid) == (LoopStop.TIMED_OUT, 0)


def test_the_frozen_policy_is_the_one_this_code_still_runs() -> None:
    """Policy 6 is frozen for the paired comparison: its digests must not move before it."""
    prompts = load(SYSTEM), load(TASK)
    recorded = {job["arm"]: job for job in _jobs(JOB_LOOP_POLICY6)}
    for job in recorded.values():
        assert job["policy_hash"] == job_policy(job["model"], DEFAULT_BUDGET, *prompts)
    assert set(recorded) == {"fixed", "1.5b", "7b"}


def test_the_plain_search_against_its_declaration() -> None:
    """DECLARED.md: the same 11 mechanisms, 283 replays against 326, and so the fixed policy."""
    jobs = _jobs(JOB_LOOP_PLAIN)
    reports = {
        (job["arm"], job["incident"]): _job_report(JOB_LOOP_PLAIN, job["arm"], job["incident"])
        for job in jobs
    }
    incidents = {job["incident"] for job in _jobs(JOB_LOOP_POLICY4)}
    incidents |= {job["incident"] for job in _jobs(JOB_LOOP_POLICY4_HELDOUT)}
    assert set(reports) == {(arm, name) for arm in ("fixed", "plain") for name in incidents}
    assert len(jobs) == 74
    differ = set()
    for name in incidents:
        fixed, plain = reports["fixed", name].submission, reports["plain", name].submission
        assert fixed is not None
        assert plain is not None
        assert plain.polluter == _plain_polluter(name)
        if (fixed.polluter, fixed.handle) != (plain.polluter, plain.handle):
            differ.add(name)
    assert differ == {"ljson-delete", "pydbvolve-load-config"}
    assert _already_judged(JOB_LOOP_PLAIN) == {
        Verdict.MECHANISM_SUPPORTED: 22,
        Verdict.ORDER_WITNESS_ONLY: 2,
    }
    paid = Counter({"fixed": 0, "plain": 0})
    for (arm, _), report in reports.items():
        paid[arm] += report.probes_paid
        assert not any("TIMEOUT" in step for step in report.steps)
    assert paid == {"fixed": 283, "plain": 326}


def _plain_polluter(incident: str) -> str:
    """The polluter the published plain search narrowed this incident to."""
    path = HELDOUT / f"{incident}.ddmin.json"
    if not path.is_file():
        path = REPO / "results" / "search" / f"{incident}.json"
    polluter = SearchReport.model_validate_json(path.read_text()).polluter
    assert polluter is not None
    return polluter


def test_the_existing_tool_against_its_declaration() -> None:
    """DECLARED.md: not run on 3.6, broken on old pytests, the fixed polluter on the other 25."""
    record = json.loads((EXISTING_TOOL_DEV / "runs.json").read_text())
    assert record["commit"] == "1b219c56257768bc02a5d057d6ed348ddb95aab7"
    rows = {row["incident"]: row for row in record["runs"]}
    assert set(rows) == {job["incident"] for job in _jobs(JOB_LOOP_PLAIN) if job["arm"] == "fixed"}
    old_pytest = {"l293d-force-selection", "metcli-met-request"}
    runs = Counter[str]()
    for name, row in rows.items():
        manifest = IncidentManifest.model_validate_json(
            (REPO / "benchmark" / "public" / f"{name}.json").read_bytes()
        )
        tool = ToolReport.model_validate_json(
            (EXISTING_TOOL_DEV / "tool" / f"{name}.json").read_text()
        )
        assert tool.incident == manifest.digest()
        assert (row["outcome"], row["polluter"], row["pytest_runs"]) == (
            tool.outcome,
            tool.polluter,
            tool.pytest_runs,
        )
        assert not [line for line in tool.progress if "Traceback" in line or 'File "' in line]
        witness = EXISTING_TOOL_DEV / "witness" / f"{name}.json"
        if manifest.runner.python_version == "3.6":
            assert tool.outcome is ToolOutcome.NOT_COMPATIBLE
            runs["not run"] += 1
        elif name in old_pytest:
            assert (tool.outcome, tool.error, tool.pytest_runs) == (
                ToolOutcome.BROKE,
                "FileNotFoundError",
                1,
            )
        else:
            assert tool.outcome is ToolOutcome.FOUND
            pair = WitnessReport.model_validate_json(witness.read_text())
            assert pair.established
            assert pair.polluter == tool.polluter
            fixed = _job_report(JOB_LOOP_PLAIN, "fixed", name).submission
            assert fixed is not None
            assert fixed.polluter == tool.polluter
            runs["pytest"] += tool.pytest_runs
            continue
        assert not witness.exists()
    assert runs == {"not run": 10, "pytest": 158}


def test_the_plain_search_jobs_lost_to_sleep_are_reported_with_their_rerun() -> None:
    lost = json.loads((JOB_LOOP_PLAIN / "lost.json").read_text())["lost"]
    rerun = {(job["arm"], job["incident"]) for job in _jobs(JOB_LOOP_PLAIN) if job["rerun"]}
    assert len(lost) == 5
    assert {(entry["arm"], entry["incident"]) for entry in lost} == rerun
    for entry in lost:
        assert entry["exit"] == 2
        assert entry["message"].endswith("[STALE]")
        assert entry["stale_attempt"].startswith(f"{entry['run_id']}/probe/")


def test_policy_6_offered_a_claim_only_for_a_handle_already_rescued() -> None:
    """Expectation 2, from the rebuilt offers and from what each step before them showed."""
    jobs = {(job["arm"], job["incident"]): job for job in _jobs(JOB_LOOP_POLICY6)}
    offers = json.loads((JOB_LOOP_POLICY6 / "offers.json").read_text())["decisions"]
    asked: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for offer in offers:
        asked.setdefault((offer["arm"], offer["incident"]), []).append(offer)
    assert set(asked) == {key for key, job in jobs.items() if job.get("requests")}
    assert len(offers) == 50
    for key, decisions in asked.items():
        report = _job_report(JOB_LOOP_POLICY6, *key)
        assert [offer["request"] for offer in decisions] == jobs[key]["requests"]
        assert not any("MISSING_EVIDENCE" in step for step in report.steps)
        tried: set[str] = set()
        rescued: set[str] = set()
        for offer, step in zip(decisions, _model_steps(report), strict=True):
            assert set(offer["restore"]) == set(offer["polluter_handles"]) - tried
            assert set(offer["claim"]) == rescued
            if step["action"] == "probe":
                tried.add(step["handle"])
                rescued |= {step["handle"]} if step["result"] == "pass" else set()
            elif step["handle"] is not None:
                assert step["handle"] in rescued


CANCELLATION = REPO / "results" / "cancellation"


def _cancelled_run(case: str) -> tuple[dict[str, Any], dict[str, Any], JobReport]:
    audit = json.loads((CANCELLATION / case / "ledger.json").read_text())
    (request,) = audit["cancellation"]
    replay = JobReport.model_validate_json((CANCELLATION / case / "replay.json").read_text())
    assert audit["schema_version"] == 2
    assert audit["run"]["verdict"] == Verdict.CANCELLED.value
    closing = audit["events"][-1]
    assert closing["kind"] == "closed"
    assert closing["payload"]["reason"] == (
        f"cancellation requested at {request['requested_ms']}: {request['reason']}"
    )
    reserved = [event["at_ms"] for event in audit["events"] if event["kind"] == "reserved"]
    assert reserved
    assert all(at < request["requested_ms"] for at in reserved)
    assert (replay.stop, replay.verdict, replay.submission) == (
        LoopStop.CANCELLED,
        Verdict.CANCELLED,
        None,
    )
    assert (replay.probes_paid, replay.decisions_paid) == (0, 0)
    return audit, request, replay


def test_a_cancelled_live_job_stopped_before_its_next_replay_and_closed_its_own_run() -> None:
    audit, request, replay = _cancelled_run("a")
    report = JobReport.model_validate_json((CANCELLATION / "a" / "report.json").read_text())
    assert (report.stop, report.verdict, report.submission) == (
        LoopStop.CANCELLED,
        Verdict.CANCELLED,
        None,
    )
    assert {attempt["state"] for attempt in audit["attempts"]} == {"committed"}
    assert report.probes_paid == len(audit["attempts"]) == replay.probes_reused
    assert replay.steps == report.steps
    # The worker the request was meant for closed the run, under the fence it was recorded at.
    assert audit["events"][-1]["fence"] == request["fence"]


def test_ow_cancel_closed_the_run_of_a_killed_worker_once_its_lease_ended() -> None:
    audit, request, replay = _cancelled_run("b")
    states = [attempt["state"] for attempt in audit["attempts"]]
    assert states == ["committed"] * 3 + ["lost"]
    lost = audit["attempts"][-1]
    assert lost["actual"] == lost["worst"]
    claims = [event for event in audit["events"] if event["kind"] == "lease_claimed"]
    assert [claim["payload"]["worker"] for claim in claims] == ["ow-investigate", "ow-cancel"]
    assert claims[-1]["at_ms"] >= claims[0]["payload"]["until_ms"]
    assert audit["events"][-1]["fence"] == claims[-1]["fence"] == request["fence"] + 1
    assert replay.probes_reused == 3


LEDGER_BACKUP = REPO / "results" / "ledger-backup"


def test_policy_6_jobs_replay_identically_from_restored_backups() -> None:
    compare = json.loads((LEDGER_BACKUP / "a" / "compare.json").read_text())
    jobs = json.loads((REPO / "results" / "job-loop-policy6" / "jobs.json").read_text())["jobs"]
    assert {(row["arm"], row["incident"]) for row in compare["rows"]} == {
        (job["arm"], job["incident"]) for job in jobs
    }
    assert (compare["jobs"], compare["identical"], compare["problems"]) == (24, 24, [])
    assert all(row["same"] and row["paid"] == 0 for row in compare["rows"])
    timeline = (LEDGER_BACKUP / "timeline.txt").read_text()
    for arm in ("fixed", "1.5b", "7b"):
        assert f"A {arm}: the original ledger file is unchanged" in timeline
        restored = (LEDGER_BACKUP / "a" / arm / "restore.txt").read_text().splitlines()
        assert restored[-1] == "  no run could still spend; every run is as the backup holds it"


def test_a_restored_copy_never_paid_for_what_the_original_did_after_its_backup() -> None:
    ledgers = json.loads((LEDGER_BACKUP / "b" / "ledgers.json").read_text())
    original, restored = ledgers["original"], ledgers["restored"]
    report = JobReport.model_validate_json((LEDGER_BACKUP / "b" / "report.json").read_text())
    again = JobReport.model_validate_json((LEDGER_BACKUP / "b" / "again.json").read_text())
    assert original["run_id"] == restored["run_id"] == report.run_id == again.run_id
    assert (original["phase"], restored["phase"], restored["verdict"]) == (
        "verifying",
        "closed",
        Verdict.CANCELLED.value,
    )
    assert original["attempts"] == ["committed"] * report.probes_paid
    assert restored["attempts"] == ["committed"] * 3 + ["lost"]
    assert restored["spent"]["executions"] == 4 < original["spent"]["executions"]
    assert (again.stop, again.verdict, again.probes_paid, again.probes_reused) == (
        LoopStop.CANCELLED,
        Verdict.CANCELLED,
        0,
        3,
    )
    (reason,) = restored["cancellation"]
    assert reason.startswith("restored from a backup taken at ")
    assert original["cancellation"] == []


CODE_INDEX = REPO / "results" / "code-index"
SHOWN = {"path", "qualname", "kind", "lines", "edge", "hit"}


def test_code_index_writer_recall_against_its_declaration() -> None:
    """DECLARED.md: 11 verified handles; locate's first five against a plain text search's."""
    declared = (CODE_INDEX / "DECLARED.md").read_text(encoding="utf-8")
    record = json.loads((CODE_INDEX / "stage-2" / "units.json").read_text())
    summary, units = record["summary"], {u["incident"]: u for u in record["units"]}
    assert summary["code_commit"].startswith("46b9abf")
    assert set(units) == set(re.findall(r"^\| `([\w-]+)` \| `", declared, flags=re.MULTILINE))
    assert (summary["units_measured"], summary["left_out"]) == (11, [])
    for incident, unit in units.items():
        assert f"| `{incident}` | `{unit['handle']}` | `{unit['polluter']}` |" in declared
        for arm in ("index", "text"):
            top = unit[arm]["top"]
            assert len(top) <= 5
            assert all(set(entry) <= SHOWN for entry in top)
            hits = [n for n, entry in enumerate(top, 1) if entry["hit"]]
            assert unit[arm]["first_hit"] == (hits[0] if hits else None)
    found = {i for i, u in units.items() if u["index"]["first_hit"] is not None}
    assert found == {
        "clashogram-lang",
        "config-better-xdg-cache",
        "crom-auto-id",
        "identixone-version",
        "parse_it-envvar",
    }
    text = {i for i, u in units.items() if u["text"]["first_hit"] is not None}
    assert text == {"crom-auto-id", "identixone-version", "policyuniverse-expand"}
    assert (summary["index_hits_at_5"], summary["text_hits_at_5"]) == (5, 3)
    # Stage 3 goes ahead: the index found more writers than the text search.
    assert summary["index_hits_at_5"] > summary["text_hits_at_5"]


def test_code_index_trees_are_the_trees_the_jobs_ran_on() -> None:
    trees = json.loads((CODE_INDEX / "stage-2" / "trees.json").read_text())["trees"]
    jobs = {job["incident"]: job for job in _jobs(JOB_LOOP_PLAIN) if job["arm"] == "fixed"}
    assert sorted(i for tree in trees for i in tree["incidents"]) == sorted(jobs)
    assert len(trees) == 35
    for tree in trees:
        assert tree["same_tree_as_jobs"]
        assert all(jobs[i]["source_tree"] == tree["tree"] for i in tree["incidents"])
    notes = Counter(file["note"] for tree in trees for file in tree["unsupported"])
    assert notes == {"its path looks like a secret": 91, "does not parse under this Python": 5}


def test_the_name_fix_left_every_unit_as_measured_and_refuses_three_files() -> None:
    declared = json.loads((CODE_INDEX / "stage-2" / "units.json").read_text())
    after = json.loads((CODE_INDEX / "after-the-name-fix" / "units.json").read_text())
    assert after["summary"]["code_commit"].startswith("94a64e0")
    assert [(u["index"], u["text"]) for u in after["units"]] == [
        (u["index"], u["text"]) for u in declared["units"]
    ]
    trees = json.loads((CODE_INDEX / "after-the-name-fix" / "trees.json").read_text())["trees"]
    refused = [
        (tree["recipe"], file["path"])
        for tree in trees
        for file in tree["unsupported"]
        if file["note"] == "its path looks like a secret"
    ]
    assert refused == [
        ("authnzerver", "authnzerver/actions/apikey.py"),
        ("authnzerver", "authnzerver/actions/apikey_nosession.py"),
        ("authnzerver", "authnzerver/tests/test_apikey_nosession.py"),
    ]
    assert sum(tree["definitions"] for tree in trees) == 10_469


ROLLBACK = REPO / "results" / "rollback"
ROLLBACK_BUNDLES = (
    "parse_it-claim-TEST_ENV",
    "parse_it-control-test_env",
    "config-better-claim-XDG_CACHE_HOME",
)


def _rollback_record() -> dict[str, Any]:
    record: dict[str, Any] = json.loads((ROLLBACK / "rehearsal.json").read_text())
    return record


def test_rollback_rehearsal_ran_at_its_declaration_and_went_back_to_0_5_0() -> None:
    """ADR 0039, items 1 and 2: the checked 0.5.0 wheel, and this commit's job at schema 6."""
    record = _rollback_record()
    assert (record["commit"][:7], record["dirty"], record["previous"], record["error"]) == (
        "b079779",
        False,
        "v0.5.0",
        None,
    )
    exits = {step["step"]: step["exit"] for step in record["steps"]}
    assert record["wheel_matches_sha256sums"]
    assert (exits["download"], exits["install"], record["versions"]["previous"]) == (
        0,
        0,
        "ow 0.5.0",
    )
    assert exits["current-job"] == 0
    assert record["ledger_after_current_job"]["schema"] == 6
    commands = (ROLLBACK / "commands.txt").read_text()
    assert "/Users/" not in commands
    assert "/home/" not in commands


def test_0_5_0_refused_the_newer_ledger_and_made_the_same_claim_in_a_new_one() -> None:
    """ADR 0039, items 3 and 4."""
    record = _rollback_record()
    exits = {step["step"]: step["exit"] for step in record["steps"]}
    assert exits["previous-given-the-ledger"] == 2
    assert "unsupported ledger schema 6; this build reads 1" in record["previous_refusal"]
    assert record["ledger_after_refusal"] == record["ledger_after_current_job"]
    assert exits["previous-job"] == 0
    assert record["previous_ledger"]["schema"] == 1
    current = json.loads((ROLLBACK / "current-job.json").read_text())
    previous = json.loads((ROLLBACK / "previous-job.json").read_text())
    for report in (current, previous):
        report["submission"] = json.loads(
            json.dumps(report["submission"]).replace(report["run_id"], "RUN")
        )
    assert current["submission"] == previous["submission"]
    assert current["submission"]["claim_level"] == "mechanism"
    assert current["submission"]["handle"] == {"kind": "env", "name": "TEST_ENV"}
    assert current["policy_hash"] == previous["policy_hash"]
    assert [_untimed(s) for s in current["steps"]] == [_untimed(s) for s in previous["steps"]]
    assert current["probes_paid"] == previous["probes_paid"] == 5


@pytest.mark.parametrize("name", ROLLBACK_BUNDLES)
def test_0_5_0_replayed_a_published_bundle_to_its_signed_verdict(name: str) -> None:
    """ADR 0039, item 5: two mechanism claims and a partial verdict."""
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    bundle = load_bundle(REPO / "results" / "bundles" / name / "manifest.json", trusted_key=public)
    replay = ReplayReport.model_validate_json((ROLLBACK / f"{name}.replay.json").read_text())
    assert replay.status is ReplayStatus.REPRODUCED
    assert replay.candidate_digest == bundle.signed.statement.candidate_digest
    assert replay.signed_verdict is replay.replayed_verdict is bundle.manifest.verdict
    assert _rollback_record()["previous_replays"][name]["exit"] == 0


def test_rolling_forward_replayed_the_job_from_its_ledger_paying_nothing() -> None:
    """ADR 0039, item 6: the same run, submission and steps; the ledger left byte for byte."""
    record = _rollback_record()
    current = JobReport.model_validate_json((ROLLBACK / "current-job.json").read_text())
    forward = JobReport.model_validate_json((ROLLBACK / "forward-job.json").read_text())
    assert forward.run_id == current.run_id
    assert forward.submission == current.submission
    assert forward.steps == current.steps
    assert (forward.probes_paid, forward.probes_reused) == (0, current.probes_paid)
    assert record["ledger_after_roll_forward"] == record["ledger_after_refusal"]


APP_DEMO = REPO / "results" / "github-app-demonstration"
APP_DEMO_BUNDLE = APP_DEMO / "orderwitness-demo-claim-DEMO_GREETING_STYLE"


def test_the_app_demonstration_verdict_is_authentic_and_its_bundle_was_accepted() -> None:
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    candidate = Candidate.model_validate_json((APP_DEMO / "candidate.json").read_bytes())
    verdict = (APP_DEMO / "verdict.json").read_text()
    statement = check_verdict(verdict, public, candidate=candidate).statement
    assert statement.verdict is Verdict.MECHANISM_SUPPORTED
    assert str(candidate.handle) == "env:DEMO_GREETING_STYLE"
    assert candidate.polluter == "tests/test_cli.py::test_the_cli_honours_the_loud_style"
    bundle = load_bundle(APP_DEMO_BUNDLE / "manifest.json", trusted_key=public)
    assert (APP_DEMO_BUNDLE / "verdict.json").read_text() == verdict
    reviewed = disposition(read_reviews(bundle))
    assert reviewed is not None
    assert reviewed.decision is Decision.ACCEPTED


def test_the_posted_check_is_the_one_its_signed_bundle_renders() -> None:
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    _, check = load_check(APP_DEMO_BUNDLE, public)
    posted = json.loads((APP_DEMO / "check.json").read_text())
    assert posted["digest"] == check.digest()
    assert (posted["repository"], posted["sha"], posted["title"]) == (
        check.repository,
        check.sha,
        check.title,
    )
    assert posted["conclusion"] == "neutral"
    assert posted["url"].startswith(f"https://github.com/{check.repository}/runs/")


def test_the_app_demonstration_names_no_local_path_and_records_the_failed_run() -> None:
    for path in APP_DEMO.rglob("*"):
        if path.is_file():
            text = path.read_text()
            assert "/Users/" not in text
            assert "/home/" not in text
    deliveries = json.loads((APP_DEMO / "deliveries.json").read_text())
    completed = [
        d for d in deliveries if (d["event"], d["action"]) == ("workflow_run", "completed")
    ]
    assert [d["status_code"] for d in completed] == [202]


FORCE_PUSH = REPO / "results" / "force-push"


def test_the_force_push_demonstration_withheld_the_check_then_posted_it_once() -> None:
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    candidate = Candidate.model_validate_json((FORCE_PUSH / "candidate.json").read_bytes())
    verdict = (FORCE_PUSH / "verdict.json").read_text()
    statement = check_verdict(verdict, public, candidate=candidate).statement
    assert statement.verdict is Verdict.MECHANISM_SUPPORTED
    bundle = load_bundle(FORCE_PUSH / "bundle" / "manifest.json", trusted_key=public)
    assert (FORCE_PUSH / "bundle" / "verdict.json").read_text() == verdict
    reviewed = disposition(read_reviews(bundle))
    assert reviewed is not None
    assert reviewed.decision is Decision.ACCEPTED
    _, check = load_check(FORCE_PUSH / "bundle", public)
    assert check.sha == candidate.incident.revision
    sha = check.sha[:12]
    assert (FORCE_PUSH / "publish-1.log").read_text() == (
        f"not published: commit {sha} is no longer on branch force-push-demo (GitHub compares "
        "it as ahead, 1 ahead). A check is posted only while its commit is on a branch it was "
        "tested on (ADR 0043)\nexit=1\n"
    )
    posted = (FORCE_PUSH / "publish-2.log").read_text().splitlines()
    assert posted[0].endswith(f"at {sha}: posted: {check.title}")
    assert posted[1] == "  the commit is on branch force-push-demo"
    assert (
        (FORCE_PUSH / "publish-3.log")
        .read_text()
        .splitlines()[0]
        .endswith(f"at {sha}: already published: {check.title}")
    )
    made = json.loads((FORCE_PUSH / "check.json").read_text())
    assert (made["digest"], made["sha"], made["conclusion"]) == (
        check.digest(),
        check.sha,
        "neutral",
    )
    assert made["url"] == posted[2].strip()
    updates = [
        (a["activity_type"], a["before"], a["after"])
        for a in json.loads((FORCE_PUSH / "branch-activity.json").read_text())
    ]
    main = "a0f727408603"
    assert updates == [
        ("branch_creation", "0" * 12, sha),
        ("force_push", sha, main),
        ("push", main, sha),
    ]


def test_the_force_push_demonstration_names_no_local_path() -> None:
    for path in FORCE_PUSH.rglob("*"):
        if path.is_file():
            text = path.read_text()
            assert "/Users/" not in text
            assert "/home/" not in text
            assert "~/" not in text


CASE_STUDIES = REPO / "results" / "case-studies"


def test_the_partial_verdict_on_wcraas_is_signed_and_restore_moves_the_failure() -> None:
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    signed = CASE_STUDIES / "signed"
    candidate = Candidate.model_validate_json(
        (signed / "wcraas_common-env.candidate.json").read_bytes()
    )
    verdict = (signed / "wcraas_common-env.verdict.json").read_text()
    statement = check_verdict(verdict, public, candidate=candidate).statement
    assert statement.verdict is Verdict.ORDER_WITNESS_ONLY
    assert str(candidate.handle) == "env:COTTONTAIL_HOST"
    assert statement.report is not None
    seen: dict[str, set[tuple[str, str | None]]] = {}
    for trial in statement.report.trials:
        found = trial.observation.victim_signature
        seen.setdefault(trial.recipe.value, set()).add(
            (trial.observation.result.value, None if found is None else found.location)
        )
    target = ("target_fail", "tests/test_wcraas_common.py:20")
    assert seen == {
        "alone": {("pass", None)},
        "pair": {target},
        "restore": {("other_fail", "tests/test_wcraas_common.py:21")},
        "sham": {target},
        "transfer": {target},
    }


SOURCE_ROOTS = REPO / "results" / "source-roots"


def test_the_src_project_confirms_and_its_mechanism_is_signed_with_the_source_root() -> None:
    confirmations = sorted((SOURCE_ROOTS / "confirmations").glob("*.json"))
    assert len(confirmations) == 6
    for path in confirmations:
        assert ConfirmationReport.model_validate_json(path.read_bytes()).confirmed, path.name
    incident = IncidentManifest.model_validate_json(
        (SOURCE_ROOTS / "colonyscanalyser-test-init.incident.json").read_bytes()
    )
    assert incident.runner.source_roots == ("src",)
    signed = SOURCE_ROOTS / "signed"
    candidate = Candidate.model_validate_json(
        (signed / "colonyscanalyser-id-count.candidate.json").read_bytes()
    )
    assert candidate.incident == incident
    assert str(candidate.handle) == "attr:colonyscanalyser.base:Unique.id_count"
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    verdict = (signed / "colonyscanalyser-id-count.verdict.json").read_text()
    statement = check_verdict(verdict, public, candidate=candidate).statement
    assert statement.verdict is Verdict.MECHANISM_SUPPORTED
    job = JobReport.model_validate_json(
        (SOURCE_ROOTS / "colonyscanalyser-test-init.job.json").read_bytes()
    )
    assert job.submission is not None
    assert job.submission.handle == candidate.handle
    assert (job.probes_paid, job.decisions_paid) == (8, 0)
    sample = json.loads((REPO / "results" / "screening" / "sample.json").read_text())
    pairs = next(r["pairs"] for r in sample["order"] if r["url"] == incident.repository)
    recorded = next(p["polluters"] for p in pairs if p["victim"] == incident.victim)
    assert job.submission.polluter in recorded


OLD_PYTEST = REPO / "results" / "old-pytest"


def test_three_of_the_six_projects_with_an_old_pytest_confirm() -> None:
    attempts = json.loads((OLD_PYTEST / "attempts.json").read_text())["attempts"]
    records = [
        json.loads(line)
        for line in (REPO / "results" / "screening" / "records.jsonl").read_text().splitlines()
    ]
    screened = {r["position"]: r for r in records}
    assert [a["position"] for a in attempts] == [5, 63, 77, 93, 135, 152]
    for attempt in attempts:
        record = screened[attempt["position"]]
        assert record["status"] == "collection_failed"  # the recorded outcome is not rewritten
        assert (attempt["image"], attempt["revision"]) == (record["image"], record["revision"])
    confirmed = {a["position"]: sum(p["confirmed"] for p in a["pairs"]) for a in attempts}
    assert confirmed == {5: 0, 63: 3, 77: 1, 93: 0, 135: 0, 152: 1}
    reports = sorted((OLD_PYTEST / "confirmations").glob("*.json"))
    assert len(reports) == 5
    for path in reports:
        assert ConfirmationReport.model_validate_json(path.read_bytes()).confirmed, path.name


def test_the_old_pytest_claims_got_one_mechanism_and_one_untested_transfer() -> None:
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    verdicts = {}
    for name in ("debinterface", "pook"):
        signed = OLD_PYTEST / "signed"
        candidate = Candidate.model_validate_json((signed / f"{name}.candidate.json").read_bytes())
        incident = (OLD_PYTEST / "incidents" / f"{name}.incident.json").read_bytes()
        assert candidate.incident == IncidentManifest.model_validate_json(incident)
        job = JobReport.model_validate_json((OLD_PYTEST / "jobs" / f"{name}.job.json").read_bytes())
        assert job.submission is not None
        assert (job.submission.handle, job.decisions_paid) == (candidate.handle, 0)
        verdict = (signed / f"{name}.verdict.json").read_text()
        verdicts[name] = check_verdict(verdict, public, candidate=candidate).statement
    assert verdicts["debinterface"].verdict is Verdict.MECHANISM_SUPPORTED
    assert verdicts["pook"].verdict is Verdict.ORDER_WITNESS_ONLY
    report = verdicts["pook"].report
    assert report is not None
    transfers = [t.observation.reason for t in report.trials if t.recipe is Recipe.TRANSFER]
    assert transfers == ["donor_invalid"] * 3


OLD_NODE_IDS = REPO / "results" / "old-node-ids"


def test_one_of_the_three_projects_with_old_node_ids_confirms_with_a_pair_only() -> None:
    attempts = json.loads((OLD_NODE_IDS / "attempts.json").read_text())["attempts"]
    confirmed = {a["position"]: [p["confirmed"] for p in a["pairs"]] for a in attempts}
    assert confirmed == {48: [False] * 2, 107: [True] * 3, 135: [False] * 2}
    assert {p["draft"] for a in attempts for p in a["pairs"] if not p["confirmed"]} == {
        "order_does_not_fail"
    }
    reports = sorted((OLD_NODE_IDS / "confirmations").glob("*.json"))
    assert len(reports) == 3
    for path in reports:
        assert ConfirmationReport.model_validate_json(path.read_bytes()).confirmed, path.name
    incident = IncidentManifest.model_validate_json(
        (OLD_NODE_IDS / "pyswarms.incident.json").read_bytes()
    )
    assert not any("::()" in node for node in incident.order)
    job = JobReport.model_validate_json((OLD_NODE_IDS / "pyswarms.job.json").read_bytes())
    assert job.submission is not None
    assert job.submission.handle is None
    assert (job.probes_paid, job.decisions_paid) == (9, 0)


OWN_METADATA = REPO / "results" / "own-metadata"


def test_both_projects_that_look_themselves_up_confirm_with_a_pair_only() -> None:
    attempts = json.loads((OWN_METADATA / "attempts.json").read_text())["attempts"]
    confirmed = {a["position"]: [p["confirmed"] for p in a["pairs"]] for a in attempts}
    assert confirmed == {72: [True, True, False], 127: [True, True]}
    reports = sorted((OWN_METADATA / "confirmations").glob("*.json"))
    assert len(reports) == 4
    for path in reports:
        assert ConfirmationReport.model_validate_json(path.read_bytes()).confirmed, path.name
    for attempt, name, replays in zip(attempts, ("h5nav", "instabrade"), (8, 9), strict=True):
        incident = IncidentManifest.model_validate_json(
            (OWN_METADATA / f"{name}.incident.json").read_bytes()
        )
        assert list(incident.runner.distributions) == attempt["installed"]
        job = JobReport.model_validate_json((OWN_METADATA / f"{name}.job.json").read_bytes())
        assert job.submission is not None
        assert job.submission.handle is None
        assert (job.probes_paid, job.decisions_paid) == (replays, 0)


PULL_INTAKE = REPO / "results" / "pull-intake"


def test_the_pull_demonstration_took_a_failed_run_from_the_log_to_a_claim() -> None:
    pulled = (PULL_INTAKE / "pull-1.log").read_text().splitlines()
    assert pulled[-1].startswith("pulled 4 new deliveries from 12 logged attempts; 6 skipped")
    work = (PULL_INTAKE / "work-1.log").read_text()
    assert "pulled 4 new deliveries from 16 logged attempts; 10 skipped" in work
    assert "(workflow_run): recorded (202): run 51239334831 failed" in work
    assert "commit c60cc555cc33 of repository 1507148046: snapshotted: 14 files" in work
    jobs = work.split("job submitted a mechanism claim, by the fixed policy")[1:]
    assert len(jobs) == 2
    assert all("handle:   env:DEMO_GREETING_STYLE" in job for job in jobs)
    assert "probes: 5 paid, 0 from the record" in jobs[1]
    again = (PULL_INTAKE / "work-2.log").read_text()
    assert again.startswith("pulled 0 new deliveries from 16 logged attempts; 14 skipped")
    assert again.count("probes: 0 paid, 5 from the record") == 2
    assert "probes: 5 paid" not in again


def test_every_logged_payload_serialized_back_to_its_signed_bytes() -> None:
    log = json.loads((PULL_INTAKE / "delivery-log.json").read_text())["attempts"]
    assert len(log) == 16
    assert all(a["compact_carries_signature"] and a["guid_is_the_delivery_header"] for a in log)
    today = [a for a in log if a["delivered_at"].startswith("2026-12-23")]
    assert {(a["status_code"], a["status"]) for a in today} == {(502, "failed to connect to host")}


def test_the_pull_demonstration_names_no_local_path() -> None:
    for path in PULL_INTAKE.iterdir():
        text = path.read_text()
        assert "/Users/" not in text
        assert "/home/" not in text
        assert "~/" not in text


def test_policy_7_against_its_declaration() -> None:
    """DECLARED.md: no verified mechanism, code tools used on 4 or more jobs, at most 73 replays."""
    declared = (JOB_LOOP_POLICY7 / "DECLARED.md").read_text(encoding="utf-8")
    record = json.loads((JOB_LOOP_POLICY7 / "jobs.json").read_text())
    assert record["code_commit"] == "1899bd2cb7dfa8d64f4198176425af013a3aea2d"
    assert record["withheld"] == 0
    jobs = {job["incident"]: job for job in record["jobs"]}
    before = {job["incident"]: job for job in _jobs(JOB_LOOP_POLICY6) if job["arm"] == "1.5b"}
    assert set(jobs) == set(before)
    assert all(f"`{incident}`" in declared for incident in jobs)
    prompts = load(READING_SYSTEM), load(READING_TASK)
    reports = {}
    for incident, job in jobs.items():
        assert job["arm"] == "1.5b-reads"
        assert job["policy_hash"] == job_policy(
            job["model"], DEFAULT_BUDGET, *prompts, reads_code=True
        )
        old = before[incident]
        assert (job["image"], job["source_tree"]) == (old["image"], old["source_tree"])
        reports[incident] = _job_report(JOB_LOOP_POLICY7, "1.5b-reads", incident)
    # 1. No verified mechanism: the 1.5B claimed none, and rescued no victim to be offered one.
    for report in reports.values():
        assert report.submission is not None
        assert report.submission.claim_level.value == "order_witness"
        restores = [step for step in report.steps if '"recipe":"restore"' in step]
        assert not [step for step in restores if '"outcome":"pass"' in step]
    # 2. It located or read on 4 of the 8 jobs.
    used = {incident for incident, job in jobs.items() if job["locates"] or job["reads"]}
    assert used == {
        "config-better-xdg-cache",
        "terrascan-failures",
        "wcraas_common-env",
        "webssh-maxconn",
    }
    assert sum(job["reads"] for job in jobs.values()) == 1
    # 3. 59 replays, under the declared 73 and policy 6's 65: one restore, where policy 6 made 7.
    assert sum(report.probes_paid for report in reports.values()) == 59
    assert sum(_job_report(JOB_LOOP_POLICY6, "1.5b", i).probes_paid for i in jobs) == 65
    assert sum(job["restores"] for job in jobs.values()) == 1


def test_the_policy_7_job_lost_to_sleep_is_reported_with_its_rerun() -> None:
    lost = json.loads((JOB_LOOP_POLICY7 / "lost.json").read_text())["lost"]
    assert [(entry["incident"], entry["ledger"], entry["exit"]) for entry in lost] == [
        ("webssh-maxconn", "1.5b-reads", 2)
    ]
    assert lost[0]["said"].endswith("[STALE]")
    rerun = [job for job in _jobs(JOB_LOOP_POLICY7) if job["ledger"] != "1.5b-reads"]
    assert [(job["incident"], job["ledger"]) for job in rerun] == [
        ("webssh-maxconn", "1.5b-reads-rerun")
    ]


PAIRED = REPO / "results" / "paired-analysis" / "development"
PAIRED_TABLES = {"plain-search": "job-loop-plain", "policy-6": "job-loop-policy6"}
PAIRED_COMPARISONS = {
    "fixed-against-plain": "plain-search",
    "7b-against-fixed": "policy-6",
    "1.5b-against-fixed": "policy-6",
}


def _table(name: str) -> tuple[paired.Outcome, ...]:
    path = PAIRED / f"{name}.outcomes.json"
    return paired.Outcomes.model_validate_json(path.read_bytes()).outcomes


@pytest.mark.parametrize("table", sorted(PAIRED_TABLES))
def test_each_development_outcome_rests_on_its_job_and_its_signed_verdict(table: str) -> None:
    run = REPO / "results" / PAIRED_TABLES[table]
    rows = {(row.incident, row.arm): row for row in _table(table)}
    arms = {arm for _, arm in rows}
    jobs = [
        job for job in json.loads((run / "jobs.json").read_text())["jobs"] if job["arm"] in arms
    ]
    assert sorted(rows) == sorted((job["incident"], job["arm"]) for job in jobs)
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    for job in jobs:
        row = rows[job["incident"], job["arm"]]
        report = JobReport.model_validate_json(
            (run / job["arm"] / f"{job['incident']}.json").read_bytes()
        )
        manifest = IncidentManifest.model_validate_json(
            (REPO / "benchmark" / "public" / f"{job['incident']}.json").read_bytes()
        )
        assert row.repository == manifest.repository.rstrip("/")
        assert (row.kind, row.seed) == (paired.Kind.POSITIVE, 0)
        assert row.replays == report.spent.executions
        assert row.decisions == report.spent.decisions
        durations = [int(m.group(1)) for s in report.steps if (m := re.search(r"\((\d+) ms\)$", s))]
        assert row.runner_s == pytest.approx(sum(durations) / 1000)
        submission = report.submission
        if submission is None:
            assert (row.claim, row.verdict, row.evidence) == (paired.Claim.NONE, None, None)
            continue
        if submission.claim_level.value == "order_witness":
            assert (row.claim, row.verdict, row.evidence) == (
                paired.Claim.ORDER_WITNESS,
                None,
                None,
            )
            continue
        assert row.claim is paired.Claim.MECHANISM
        assert row.evidence is not None
        verdict = REPO / row.evidence
        candidate = Candidate.model_validate_json(
            verdict.with_name(verdict.name.replace(".verdict.json", ".candidate.json")).read_bytes()
        )
        statement = check_verdict(verdict.read_text(), public, candidate=candidate).statement
        assert statement.verdict is row.verdict
        assert (candidate.polluter, candidate.incident.victim) == (
            submission.polluter,
            submission.victim,
        )
        assert candidate.handle == submission.handle
        assert (candidate.image, candidate.project_tree) == (job["image"], job["source_tree"])
        assert candidate.incident.repository.rstrip("/") == row.repository


@pytest.mark.parametrize("name", sorted(PAIRED_COMPARISONS))
def test_each_published_comparison_is_what_ow_compare_gives_for_its_table(name: str) -> None:
    published = paired.Comparison.model_validate_json((PAIRED / f"{name}.json").read_bytes())
    again = paired.compare(
        _table(PAIRED_COMPARISONS[name]),
        treatment=published.treatment,
        control=published.control,
        margin=published.margin,
        seed=published.seed,
        resamples=published.resamples,
        confidence=published.confidence,
    )
    assert again == published
    assert (published.margin, published.seed, published.resamples) == (0.1, 20261223, 10_000)


def test_the_development_comparisons_say_what_the_runs_reported() -> None:
    def load(name: str) -> paired.Comparison:
        return paired.Comparison.model_validate_json((PAIRED / f"{name}.json").read_bytes())

    plain = load("fixed-against-plain")
    assert (plain.positives, plain.repositories) == (37, 35)
    assert [arm.supported for arm in plain.arms] == [11, 11]
    assert [arm.replays for arm in plain.arms] == [283, 326]
    assert plain.decision is paired.Decision.NO_WORTHWHILE_BENEFIT
    large, small = load("7b-against-fixed"), load("1.5b-against-fixed")
    assert [arm.supported for arm in large.arms] == [3, 3]
    assert large.runner_s_interval.lower > 0
    assert small.difference == pytest.approx(-3 / 8)
    assert small.interval.upper < 0
    assert small.arms[0].replays_per_success is None


SYSTEM_PACKAGES = REPO / "results" / "system-packages"


def test_the_project_that_runs_git_confirms_with_a_pair_only() -> None:
    [attempt] = json.loads((SYSTEM_PACKAGES / "attempts.json").read_text())["attempts"]
    assert [pair["confirmed"] for pair in attempt["pairs"]] == [False, True]
    reports = sorted((SYSTEM_PACKAGES / "confirmations").glob("*.json"))
    assert len(reports) == 2
    for path in reports:
        assert ConfirmationReport.model_validate_json(path.read_bytes()).confirmed, path.name
    incident = IncidentManifest.model_validate_json(
        (SYSTEM_PACKAGES / "dzonegit.incident.json").read_bytes()
    )
    job = JobReport.model_validate_json((SYSTEM_PACKAGES / "dzonegit.job.json").read_bytes())
    assert job.submission is not None
    assert job.submission.victim == incident.victim == attempt["pairs"][1]["victim"]
    assert job.submission.polluter == attempt["pairs"][1]["polluter"]
    assert job.submission.handle is None
    assert (job.probes_paid, job.decisions_paid) == (9, 0)


def test_a_recipe_s_system_lock_covers_both_architectures_from_its_own_base() -> None:
    [lock] = (REPO / "recipes").glob("*/system.lock")
    image = json.loads((lock.parent / "source.json").read_text())["image"]
    text = lock.read_text()
    assert f"# Base: {image['base']}" in text.splitlines()
    paths = [archive.path for archive in parse_lock(text)]
    assert [sum(p.endswith(f"_{a}.deb") for p in paths) for a in ("amd64", "arm64", "all")] == [
        24,
        24,
        4,
    ]


SYSTEM_COMPILERS = REPO / "results" / "system-compilers"


def test_three_of_the_four_projects_that_needed_a_compiler_confirm() -> None:
    attempts = json.loads((SYSTEM_COMPILERS / "attempts.json").read_text())["attempts"]
    lines = (REPO / "results" / "screening" / "records.jsonl").read_text().splitlines()
    screened = {r["position"]: r for r in map(json.loads, lines)}
    for attempt in attempts:
        record = screened[attempt["position"]]
        assert record["status"] == "build_failed"  # the recorded outcome is not rewritten
        assert attempt["revision"] == record["revision"]
    confirmed = {a["position"]: [p["confirmed"] for p in a["pairs"]] for a in attempts}
    assert confirmed == {42: [False] * 4, 57: [True], 66: [True] * 3, 131: [True] * 3}
    reports = sorted((SYSTEM_COMPILERS / "confirmations").glob("*.json"))
    assert len(reports) == 7
    for path in reports:
        assert ConfirmationReport.model_validate_json(path.read_bytes()).confirmed, path.name
    locks = sorted((SYSTEM_COMPILERS / "locks").glob("*.lock"))
    assert len(locks) == 4
    for path in locks:
        archives = [archive.path.rsplit("/", 1)[1] for archive in parse_lock(path.read_text())]
        assert {a.rsplit("_", 1)[1] for a in archives if a.startswith("gcc_")} == {
            "amd64.deb",
            "arm64.deb",
        }


def test_the_compiler_projects_got_one_mechanism_and_one_untested_transfer() -> None:
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    verdicts = {}
    replays = {"lib-cove": 10, "pydeploy": 8, "sdklib": 9}
    for name, paid in replays.items():
        incident = IncidentManifest.model_validate_json(
            (SYSTEM_COMPILERS / "incidents" / f"{name}.incident.json").read_bytes()
        )
        job = JobReport.model_validate_json(
            (SYSTEM_COMPILERS / "jobs" / f"{name}.job.json").read_bytes()
        )
        assert job.submission is not None
        assert (job.probes_paid, job.decisions_paid) == (paid, 0)
        if name == "sdklib":
            assert job.submission.handle is None
            continue
        signed = SYSTEM_COMPILERS / "signed"
        candidate = Candidate.model_validate_json((signed / f"{name}.candidate.json").read_bytes())
        assert (candidate.incident, candidate.handle) == (incident, job.submission.handle)
        verdict = (signed / f"{name}.verdict.json").read_text()
        verdicts[name] = check_verdict(verdict, public, candidate=candidate).statement
    assert verdicts["lib-cove"].verdict is Verdict.MECHANISM_SUPPORTED
    assert verdicts["pydeploy"].verdict is Verdict.ORDER_WITNESS_ONLY
    report = verdicts["pydeploy"].report
    assert report is not None
    transfers = [t.observation.reason for t in report.trials if t.recipe is Recipe.TRANSFER]
    assert transfers == ["donor_invalid"] * 3


def test_the_claims_for_a_separate_verifier_change_only_the_image() -> None:
    folder = REPO / "results" / "separate-verifier" / "candidates"
    names = {path.name for path in folder.glob("*.candidate.json")}
    assert names == {path.name for path in SIGNED.glob("*.candidate.json")}
    for name in names:
        frozen = Candidate.model_validate_json((folder / name).read_bytes())
        published = Candidate.model_validate_json((SIGNED / name).read_bytes())
        assert frozen.model_copy(update={"image": published.image}) == published, name


def test_the_published_claims_get_their_verdicts_in_the_vm_wherever_the_image_can_run() -> None:
    folder = REPO / "results" / "disposable-vm"
    rows = json.loads((folder / "claims.json").read_text())
    assert {row["claim"] for row in rows} == {
        path.name.removesuffix(".candidate.json") for path in SIGNED.glob("*.candidate.json")
    }
    public = load_public_key((SIGNED / "verifier.pub").read_bytes())
    ran = []
    for row in rows:
        published = check_verdict((SIGNED / f"{row['claim']}.verdict.json").read_text(), public)
        verdict = published.statement.verdict.value
        assert row["published"] == verdict
        recipe = json.loads((REPO / "recipes" / _project(row["claim"]) / "source.json").read_text())
        if recipe["image"].get("platform") == "linux/amd64":
            assert row["in_the_vm"] == Verdict.INCONCLUSIVE.value
            continue
        ran.append(row["claim"])
        assert row["in_the_vm"] == verdict
        assert row["same_arms_as_published"]
        assert all(sum(outcomes.values()) == 3 for outcomes in row["arms"].values())
    assert len(ran) == 16
    for record in ("claims-run.json", "hosted-tests-run.json"):
        run = VmRun.model_validate_json((folder / record).read_bytes())
        assert (run.seal, run.exit_status) == (dict(SEALED), 0)
    assert not Diagnosis.model_validate_json((folder / "hosted-doctor.json").read_bytes()).failed


def _project(claim: str) -> str:
    return re.split(r"-(?:claim|control)-", claim)[0]
