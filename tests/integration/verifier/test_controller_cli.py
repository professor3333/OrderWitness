import json
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, load_private_key
from orderwitness.verifier.service import verify_candidate
from tests.integration.projects import POLLUTER, VICTIM
from tests.integration.verifier.test_service import make_candidate


@pytest.fixture
def verdict(key_dir: Path, env_polluter: Path, tmp_path: Path) -> Path:
    """A real signed verdict. A stale tree keeps it fast: nothing is replayed."""
    candidate = make_candidate(env_polluter, "env:OW_FEATURE_FLAG")
    stale = candidate.model_copy(update={"project_tree": "0" * 64})
    signed = verify_candidate(stale, env_polluter, load_private_key(key_dir))
    (tmp_path / "candidate.json").write_text(stale.model_dump_json())
    path = tmp_path / "verdict.json"
    path.write_text(signed.model_dump_json(indent=2))
    return path


def check(verdict: Path, key_dir: Path, *extra: str) -> int:
    return main(
        ["check", f"--verdict={verdict}", f"--public-key={key_dir / PUBLIC_KEY_FILE}", *extra]
    )


def test_an_authentic_verdict_checks(
    verdict: Path, key_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check(verdict, key_dir, f"--candidate={verdict.parent / 'candidate.json'}") == 0
    out = capsys.readouterr().out
    assert "check: AUTHENTIC" in out
    assert "verdict:   stale" in out
    assert "signed under your own account" in out


def test_an_edited_verdict_is_rejected(
    verdict: Path, key_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    document = json.loads(verdict.read_text())
    document["statement"]["verdict"] = "inconclusive"
    verdict.write_text(json.dumps(document))
    assert check(verdict, key_dir) == 1
    assert "check: REJECTED" in capsys.readouterr().out


def test_a_verdict_for_another_candidate_is_rejected(
    verdict: Path, key_dir: Path, env_polluter: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = verdict.parent / "other.json"
    other.write_text(make_candidate(env_polluter, "env:OW_FEATURE_FLAG").model_dump_json())
    assert check(verdict, key_dir, f"--candidate={other}") == 1
    assert "different candidate" in capsys.readouterr().out


def test_a_file_that_is_not_a_public_key_is_an_input_error(
    verdict: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bogus = tmp_path / "bogus.pem"
    bogus.write_text("not a key")
    args = ["check", f"--verdict={verdict}", f"--public-key={bogus}"]
    assert main(args) == 2
    assert "not an Ed25519 public key" in capsys.readouterr().err


def test_freeze_rejects_a_polluter_that_does_not_precede_the_victim(
    env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = tmp_path / "incident.json"
    incident.write_text(
        make_candidate(env_polluter, "env:OW_FEATURE_FLAG").incident.model_dump_json()
    )
    args = [
        "freeze",
        f"--project={env_polluter}",
        f"--incident={incident}",
        f"--polluter={VICTIM}",
        "--handle=env:OW_FEATURE_FLAG",
        "--container=no-such-image:never-pulled",
        f"--out={tmp_path / 'candidate.json'}",
    ]
    assert main(args) == 2
    assert "predecessor" in capsys.readouterr().err
    args[4] = "--handle=env:API_TOKEN"
    args[3] = f"--polluter={POLLUTER}"
    assert main(args) == 2
    assert "credential" in capsys.readouterr().err
