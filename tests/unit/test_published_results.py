"""Published results must stay checkable: verdicts and bundles verify, names never collide."""

import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from orderwitness.bundle.manifest import load_bundle
from orderwitness.bundle.replay import ReplayReport, ReplayStatus
from orderwitness.curation.ipflakies import ScreeningSample
from orderwitness.curation.screening import ScreeningStatus, read_records, summary
from orderwitness.models import Verdict
from orderwitness.models.candidate import Candidate
from orderwitness.models.incident import IncidentManifest
from orderwitness.probe.confirm import ConfirmationReport
from orderwitness.probe.mechanism import MechanismReport
from orderwitness.probe.search import SearchReport, Strategy
from orderwitness.probe.witness import Recipe, WitnessReport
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
        "screened": 30,
        "source_unavailable": 2,
        "unsupported_python": 5,
        "collection_failed": 1,
        "victim_fails_alone": 2,
        "invalid_run": 1,
        "not_confirmed": 5,
        "reproduced": 14,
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


@pytest.mark.parametrize(
    "plain_path", sorted(HELDOUT.glob("*.ddmin.json")), ids=lambda p: p.name.split(".ddmin")[0]
)
def test_held_out_searches_agree_and_ranked_never_costs_more(plain_path: Path) -> None:
    plain = SearchReport.model_validate_json(plain_path.read_text())
    ranked = SearchReport.model_validate_json(
        plain_path.with_name(plain_path.name.replace(".ddmin.", ".ranked.")).read_text()
    )
    witness = WitnessReport.model_validate_json(
        plain_path.with_name(plain_path.name.replace(".ddmin.", ".witness.")).read_text()
    )
    assert (plain.strategy, ranked.strategy) == (Strategy.DDMIN, Strategy.RANKED)
    assert plain.polluter is not None
    assert ranked.polluter == plain.polluter == witness.polluter
    assert len(ranked.probes) <= len(plain.probes)
    assert witness.established


def test_the_held_out_single_key_check_stays_a_partial_verdict() -> None:
    report = MechanismReport.model_validate_json(
        (HELDOUT / "wcraas_common-env.verify-host.json").read_text()
    )
    assert report.verdict is Verdict.ORDER_WITNESS_ONLY
    assert report.holds(Recipe.TRANSFER)
    assert not report.holds(Recipe.RESTORE)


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
