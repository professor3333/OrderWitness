from pathlib import Path

import pytest

from orderwitness.cli import main as ow
from orderwitness.models import Verdict
from orderwitness.probe.mechanism import EXPECTED
from orderwitness.sandbox import ContainerRunner
from orderwitness.verifier.cli import main
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, generate_key
from orderwitness.verifier.manifest import SignedVerdict, check_verdict
from orderwitness.verifier.signing import load_public_key
from tests.integration.verifier.test_service import make_candidate


def dissent(verdict: Path) -> str:
    """The trials that disagreed with the claim, so that a failure in CI says why."""
    if not verdict.exists():
        return "no verdict was written"
    report = SignedVerdict.model_validate_json(verdict.read_text()).statement.report
    if report is None:
        return "the verdict has no trial report"
    rows = [
        f"{t.recipe.value}: {t.observation.result.value} ({t.observation.reason}, {t.wall_ms} ms)"
        for t in report.trials
        if t.observation.result is not EXPECTED[t.recipe]
    ]
    return "; ".join(rows) or "every trial agreed"


def test_the_verifier_signs_a_mechanism_it_replayed_in_containers(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key_dir = tmp_path / "keys"
    generate_key(key_dir)
    frozen = make_candidate(env_polluter, "env:OW_FEATURE_FLAG")
    image = ContainerRunner(image=guest_image).image_id()
    candidate = tmp_path / "candidate.json"
    candidate.write_text(frozen.model_copy(update={"image": image}).model_dump_json())
    out = tmp_path / "verdict.json"
    args = [f"--key-dir={key_dir}", f"--candidate={candidate}", f"--project={env_polluter}"]
    assert main(["verify", *args, f"--out={out}"]) == 0, dissent(out)
    printed = capsys.readouterr().out
    assert "verifier: MECHANISM SUPPORTED" in printed
    assert "restore  3/3 pass" in printed
    public = load_public_key((key_dir / PUBLIC_KEY_FILE).read_bytes())
    statement = check_verdict(out.read_text(), public).statement
    assert statement.verdict is Verdict.MECHANISM_SUPPORTED
    assert statement.report is not None
    assert {trial.image for trial in statement.report.trials} == {image}


def test_freeze_verify_check_end_to_end(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key_dir = tmp_path / "keys"
    assert main(["init", f"--key-dir={key_dir}"]) == 0
    incident = tmp_path / "incident.json"
    incident.write_text(
        make_candidate(env_polluter, "env:OW_FEATURE_FLAG").incident.model_dump_json()
    )
    candidate, verdict = tmp_path / "candidate.json", tmp_path / "verdict.json"
    freeze = [
        "freeze",
        f"--project={env_polluter}",
        f"--incident={incident}",
        "--polluter=test_settings.py::test_enables_feature_flag",
        "--handle=env:OW_FEATURE_FLAG",
        f"--container={guest_image}",
        f"--out={candidate}",
    ]
    assert ow(freeze) == 0
    verify = [f"--key-dir={key_dir}", f"--candidate={candidate}", f"--project={env_polluter}"]
    assert main(["verify", *verify, f"--out={verdict}"]) == 0, dissent(verdict)
    public = f"--public-key={key_dir / PUBLIC_KEY_FILE}"
    assert ow(["check", f"--verdict={verdict}", public, f"--candidate={candidate}"]) == 0
    assert "verdict:   mechanism_supported" in capsys.readouterr().out


def test_export_and_replay_reproduce_inside_containers(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key_dir = tmp_path / "keys"
    generate_key(key_dir)
    frozen = make_candidate(env_polluter, "env:OW_FEATURE_FLAG")
    image = ContainerRunner(image=guest_image).image_id()
    candidate, verdict = tmp_path / "candidate.json", tmp_path / "verdict.json"
    candidate.write_text(frozen.model_copy(update={"image": image}).model_dump_json())
    verify = [f"--key-dir={key_dir}", f"--candidate={candidate}", f"--project={env_polluter}"]
    assert main(["verify", *verify, f"--out={verdict}"]) == 0, dissent(verdict)
    public, bundle = key_dir / PUBLIC_KEY_FILE, tmp_path / "bundle"
    assert ow(["export", f"--verdict={verdict}", f"--public-key={public}", f"--out={bundle}"]) == 0
    capsys.readouterr()
    replay = ["replay", str(bundle / "manifest.json"), f"--project={env_polluter}"]
    assert ow([*replay, f"--public-key={public}"]) == 0
    out = capsys.readouterr().out
    assert "replay: REPRODUCED" in out
    assert "restore  signed 3/3, replayed 3/3 pass" in out
    assert "different image" not in out
