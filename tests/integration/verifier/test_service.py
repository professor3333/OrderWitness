from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from orderwitness.models import FailureSignature, Phase, Verdict
from orderwitness.models.candidate import Candidate
from orderwitness.models.handle import StateHandle
from orderwitness.models.incident import IncidentManifest, RunnerConfig
from orderwitness.sandbox import LocalRunner
from orderwitness.telemetry.export import VERIFIER, tracing
from orderwitness.tree import tree_digest
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, load_private_key
from orderwitness.verifier.manifest import SignedVerdict, StaleReason, check_verdict
from orderwitness.verifier.service import verify_candidate
from orderwitness.verifier.signing import load_public_key
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION
from tests.integration.verifier.conftest import STAMP, StampedRunner
from tests.unit.telemetry.test_export import read, values


def make_candidate(project: Path, handle: str, polluter: str = POLLUTER) -> Candidate:
    incident = IncidentManifest(
        schema_version=1,
        repository="https://example.invalid/fixtures/env_polluter",
        revision="0" * 40,
        runner=RunnerConfig(python_version="3.12", pytest_version="9.2.0"),
        order=(POLLUTER, UNRELATED, VICTIM),
        victim=VICTIM,
        signature=FailureSignature(
            phase=Phase.CALL, exception_type="builtins.AssertionError", location=VICTIM_LOCATION
        ),
    )
    return Candidate(
        schema_version=1,
        incident=incident,
        polluter=polluter,
        handle=StateHandle.parse(handle),
        project_tree=tree_digest(project).sha256,
        image=STAMP,
    )


def verify(
    candidate: Candidate,
    project: Path,
    runner: LocalRunner,
    key_dir: Path,
    *,
    seed: int | None = None,
) -> SignedVerdict:
    return verify_candidate(
        candidate,
        project,
        load_private_key(key_dir),
        runner_factory=lambda _c: StampedRunner(runner),
        seed=seed,
    )


def public(key_dir: Path) -> Ed25519PublicKey:
    return load_public_key((key_dir / PUBLIC_KEY_FILE).read_bytes())


def test_signs_a_supported_mechanism(runner: LocalRunner, project: Path, key_dir: Path) -> None:
    candidate = make_candidate(project, "env:OW_FEATURE_FLAG")
    signed = verify(candidate, project, runner, key_dir)
    checked = check_verdict(signed.model_dump_json(), public(key_dir), candidate=candidate)
    statement = checked.statement
    assert statement.verdict is Verdict.MECHANISM_SUPPORTED
    assert statement.report is not None
    assert len(statement.report.trials) == 15
    assert statement.project_tree_before == statement.project_tree_after == candidate.project_tree


def test_an_unrelated_handle_is_signed_as_order_witness_only(
    runner: LocalRunner, project: Path, key_dir: Path
) -> None:
    signed = verify(make_candidate(project, "env:OW_UNRELATED_SETTING"), project, runner, key_dir)
    assert signed.statement.verdict is Verdict.ORDER_WITNESS_ONLY


def test_a_harmless_predecessor_is_signed_as_inconclusive(
    runner: LocalRunner, project: Path, key_dir: Path
) -> None:
    candidate = make_candidate(project, "env:OW_FEATURE_FLAG", polluter=UNRELATED)
    assert verify(candidate, project, runner, key_dir).statement.verdict is Verdict.INCONCLUSIVE


def test_a_changed_project_is_stale_and_nothing_runs(
    runner: LocalRunner, project: Path, key_dir: Path
) -> None:
    candidate = make_candidate(project, "env:OW_FEATURE_FLAG")
    (project / "conftest.py").write_text("# edited after the candidate was frozen\n")

    def refuse(_candidate: Candidate) -> StampedRunner:
        raise AssertionError("a stale candidate must not be replayed")

    signed = verify_candidate(candidate, project, load_private_key(key_dir), runner_factory=refuse)
    assert signed.statement.verdict is Verdict.STALE
    assert signed.statement.stale_reasons == (StaleReason.PROJECT_TREE_CHANGED,)
    assert signed.statement.report is None
    check_verdict(signed.model_dump_json(), public(key_dir))


def test_the_verifier_draws_its_own_seed_unless_given_one(
    runner: LocalRunner, project: Path, key_dir: Path
) -> None:
    candidate = make_candidate(project, "env:OW_FEATURE_FLAG")
    fixed = verify(candidate, project, runner, key_dir, seed=1234)
    assert fixed.statement.report is not None
    assert fixed.statement.report.seed == 1234
    drawn = [verify(candidate, project, runner, key_dir).statement.report for _ in range(2)]
    seeds = {r.seed for r in drawn if r is not None}
    assert len(seeds) == 2


def test_a_traced_verification_times_each_trial_under_the_verifier(
    runner: LocalRunner, project: Path, key_dir: Path, tmp_path: Path
) -> None:
    candidate = make_candidate(project, "env:OW_FEATURE_FLAG")
    path = tmp_path / "trace.jsonl"
    with tracing(path, VERIFIER):
        signed = verify(candidate, project, runner, key_dir, seed=301)

    spans = read(path)
    assert {span["service"] for span in spans} == {VERIFIER}
    (verifying,) = [s for s in spans if s["name"] == "ow.verify"]
    assert values(verifying["attributes"]) == {
        "ow.candidate_digest": candidate.digest(),
        "ow.verdict": "mechanism_supported",
        "ow.stale_reasons": 0,
        "ow.verifier_key_id": signed.statement.verifier.key_id,
    }
    (check,) = [s for s in spans if s["name"] == "ow.verification"]
    assert check["parentSpanId"] == verifying["spanId"]
    assert values(check["attributes"])["ow.seed"] == 301
    trials = [s for s in spans if s["name"] == "ow.trial"]
    assert {t["parentSpanId"] for t in trials} == {check["spanId"]}
    report = signed.statement.report
    assert report is not None
    assert [
        (values(t["attributes"])["ow.arm"], values(t["attributes"])["ow.outcome"]) for t in trials
    ] == [(trial.recipe.value, trial.observation.result.value) for trial in report.trials]
    text = path.read_text()
    assert "OW_FEATURE_FLAG" not in text
    assert "test_" not in text
