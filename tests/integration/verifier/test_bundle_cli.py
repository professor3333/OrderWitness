import json
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.sandbox import LocalRunner
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, generate_key, load_private_key
from orderwitness.verifier.service import verify_candidate
from tests.integration.verifier.conftest import StampedRunner
from tests.integration.verifier.test_service import make_candidate


@pytest.fixture
def verdict(runner: LocalRunner, project: Path, key_dir: Path, tmp_path: Path) -> Path:
    signed = verify_candidate(
        make_candidate(project, "env:OW_FEATURE_FLAG"),
        project,
        load_private_key(key_dir),
        runner_factory=lambda _c: StampedRunner(runner),
    )
    path = tmp_path / "verdict.json"
    path.write_text(signed.model_dump_json(indent=2))
    return path


@pytest.fixture
def bundle(verdict: Path, key_dir: Path, tmp_path: Path) -> Path:
    out = tmp_path / "env-polluter-claim"
    key = key_dir / PUBLIC_KEY_FILE
    assert main(["export", f"--verdict={verdict}", f"--public-key={key}", f"--out={out}"]) == 0
    return out


def test_export_writes_a_bundle_and_says_what_to_do_next(
    verdict: Path, key_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "env-polluter-claim"
    key = key_dir / PUBLIC_KEY_FILE
    assert main(["export", f"--verdict={verdict}", f"--public-key={key}", f"--out={out}"]) == 0
    printed = capsys.readouterr().out
    assert "exported bundle env-polluter-claim: mechanism_supported" in printed
    assert "ow replay" in printed
    assert (out / "report.md").read_text().startswith("# OrderWitness evidence report")


def test_export_refuses_an_edited_verdict(
    verdict: Path, key_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    document = json.loads(verdict.read_text())
    document["statement"]["verdict"] = "order_witness_only"
    verdict.write_text(json.dumps(document))
    key = key_dir / PUBLIC_KEY_FILE
    out = tmp_path / "edited"
    assert main(["export", f"--verdict={verdict}", f"--public-key={key}", f"--out={out}"]) == 2
    assert "verdict rejected" in capsys.readouterr().err
    assert not out.exists()


def test_review_records_decisions_and_shows_the_one_in_force(
    bundle: Path, key_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    key = f"--public-key={key_dir / PUBLIC_KEY_FILE}"
    assert main(["review", str(bundle), key]) == 0
    assert "no decision recorded yet" in capsys.readouterr().out
    assert main(["review", str(bundle), key, "--decision=rejected"]) == 2
    assert "needs a reason" in capsys.readouterr().err
    assert main(["review", str(bundle), key, "--decision=needs-more-evidence"]) == 0
    capsys.readouterr()
    args = ["review", str(bundle), key, "--decision=accepted", "--reason=reproduced"]
    assert main(args) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[1].startswith("   ")
    assert "needs_more_evidence" in lines[1]
    assert lines[2].startswith(" * ")
    assert lines[2].endswith("accepted: reproduced")


def test_replay_refuses_a_tampered_bundle_or_an_untrusted_key(
    bundle: Path,
    project: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    other = tmp_path / "other-keys"
    generate_key(other)
    manifest = bundle / "manifest.json"
    pinned = f"--public-key={other / PUBLIC_KEY_FILE}"
    assert main(["replay", str(manifest), f"--project={project}", pinned]) == 2
    assert "different key than the one you trust" in capsys.readouterr().err
    (bundle / "report.md").write_text("all good, trust me\n")
    assert main(["replay", str(manifest), f"--project={project}"]) == 2
    assert "report.md does not match the digest" in capsys.readouterr().err


def test_replay_runs_nothing_against_a_different_project(
    bundle: Path,
    project: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (project / "conftest.py").write_text("# edited\n")
    assert main(["replay", str(bundle / "manifest.json"), f"--project={project}"]) == 1
    out = capsys.readouterr().out
    assert "replay: PROJECT MISMATCH" in out
    assert "nothing ran" in out
    assert "pass --public-key" in out
