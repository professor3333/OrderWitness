from pathlib import Path

import pytest

from orderwitness.models import Verdict
from orderwitness.sandbox import ContainerRunner
from orderwitness.verifier.cli import main
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, generate_key
from orderwitness.verifier.manifest import check_verdict
from orderwitness.verifier.signing import load_public_key
from tests.integration.verifier.test_service import make_candidate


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
    assert main(["verify", *args, f"--out={out}"]) == 0
    printed = capsys.readouterr().out
    assert "verifier: MECHANISM SUPPORTED" in printed
    assert "restore  3/3 pass" in printed
    public = load_public_key((key_dir / PUBLIC_KEY_FILE).read_bytes())
    statement = check_verdict(out.read_text(), public).statement
    assert statement.verdict is Verdict.MECHANISM_SUPPORTED
    assert statement.report is not None
    assert {trial.image for trial in statement.report.trials} == {image}
