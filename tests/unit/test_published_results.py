"""Published results must stay checkable: signed verdicts verify, and file names never collide."""

import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

from orderwitness.models import Verdict
from orderwitness.models.candidate import Candidate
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
    assert candidate_path.name.endswith(f"-{candidate.handle.name}.candidate.json")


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
