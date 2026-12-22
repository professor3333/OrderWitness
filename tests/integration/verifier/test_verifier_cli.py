from pathlib import Path

import pytest

from orderwitness.models import Verdict
from orderwitness.telemetry.export import VERIFIER
from orderwitness.verifier.cli import main
from orderwitness.verifier.keys import PRIVATE_KEY_FILE, PUBLIC_KEY_FILE
from orderwitness.verifier.manifest import check_verdict
from orderwitness.verifier.signing import load_public_key
from tests.integration.verifier.test_service import make_candidate
from tests.unit.telemetry.test_export import read, values


def test_init_creates_a_key_once(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    key_dir = tmp_path / "keys"
    assert main(["init", f"--key-dir={key_dir}"]) == 0
    assert "key id:" in capsys.readouterr().out
    assert (key_dir / PRIVATE_KEY_FILE).is_file()
    assert main(["init", f"--key-dir={key_dir}"]) == 2
    assert "already exists" in capsys.readouterr().err


def test_public_key_prints_only_the_public_half(
    key_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["public-key", f"--key-dir={key_dir}"]) == 0
    out = capsys.readouterr().out
    assert out == (key_dir / PUBLIC_KEY_FILE).read_text()
    assert "PRIVATE" not in out


def test_commands_without_a_key_explain_what_to_do(
    tmp_path: Path, env_polluter: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "none"
    assert main(["public-key", f"--key-dir={missing}"]) == 2
    assert "ow-verifier init" in capsys.readouterr().err
    candidate = tmp_path / "candidate.json"
    candidate.write_text(make_candidate(env_polluter, "env:OW_FEATURE_FLAG").model_dump_json())
    args = [f"--candidate={candidate}", f"--project={env_polluter}", f"--out={tmp_path / 'v.json'}"]
    assert main(["verify", f"--key-dir={missing}", *args]) == 2
    assert "ow-verifier init" in capsys.readouterr().err


def test_an_invalid_candidate_is_rejected_without_signing(
    key_dir: Path, tmp_path: Path, env_polluter: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    candidate = tmp_path / "candidate.json"
    candidate.write_text('{"schema_version": 1}')
    out = tmp_path / "verdict.json"
    args = [f"--key-dir={key_dir}", f"--candidate={candidate}", f"--project={env_polluter}"]
    assert main(["verify", *args, f"--out={out}"]) == 2
    assert "invalid candidate" in capsys.readouterr().err
    assert not out.exists()


def test_a_stale_candidate_gets_a_signed_stale_verdict(
    key_dir: Path, tmp_path: Path, env_polluter: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    frozen = make_candidate(env_polluter, "env:OW_FEATURE_FLAG")
    stale = frozen.model_copy(update={"project_tree": "0" * 64})
    candidate = tmp_path / "candidate.json"
    candidate.write_text(stale.model_dump_json())
    out = tmp_path / "verdict.json"
    args = [f"--key-dir={key_dir}", f"--candidate={candidate}", f"--project={env_polluter}"]
    assert main(["verify", *args, f"--out={out}"]) == 1
    assert "verifier: STALE" in capsys.readouterr().out
    public = load_public_key((key_dir / PUBLIC_KEY_FILE).read_bytes())
    assert check_verdict(out.read_text(), public).statement.verdict is Verdict.STALE


def test_a_traced_verify_writes_its_span_and_an_unwritable_trace_is_refused(
    key_dir: Path, tmp_path: Path, env_polluter: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stale = make_candidate(env_polluter, "env:OW_FEATURE_FLAG")
    stale = stale.model_copy(update={"project_tree": "0" * 64})
    candidate = tmp_path / "candidate.json"
    candidate.write_text(stale.model_dump_json())
    out = tmp_path / "verdict.json"
    args = [f"--key-dir={key_dir}", f"--candidate={candidate}", f"--project={env_polluter}"]
    (tmp_path / "a-file").write_text("")
    unwritable = tmp_path / "a-file" / "trace.jsonl"
    assert main(["verify", *args, f"--out={out}", f"--trace={unwritable}"]) == 2
    assert f"the trace file {unwritable} cannot be written" in capsys.readouterr().err
    assert not out.exists()

    trace = tmp_path / "traces" / "verify.jsonl"
    assert main(["verify", *args, f"--out={out}", f"--trace={trace}"]) == 1
    (verifying,) = read(trace)
    assert (verifying["name"], verifying["service"]) == ("ow.verify", VERIFIER)
    described = values(verifying["attributes"])
    assert (described["ow.verdict"], described["ow.stale_reasons"]) == ("stale", 1)
