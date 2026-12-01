import json
import platform
import sys
from pathlib import Path
from typing import Any

import pytest

from orderwitness.cli import main
from orderwitness.probe.witness import WitnessReport
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION


def incident(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema_version": 1,
        "repository": "https://example.invalid/fixtures/env_polluter",
        "revision": "0" * 40,
        "runner": {
            "python_version": platform.python_version(),
            "pytest_version": pytest.__version__,
            "hash_seed": "0",
        },
        "order": [POLLUTER, UNRELATED, VICTIM],
        "victim": VICTIM,
        "signature": {
            "phase": "call",
            "exception_type": "builtins.AssertionError",
            "location": VICTIM_LOCATION,
        },
    }
    return data | overrides


@pytest.fixture
def incident_file(tmp_path: Path) -> Path:
    path = tmp_path / "incident.json"
    path.write_text(json.dumps(incident()))
    return path


def witness_args(project: Path, incident_path: Path, polluter: str, *extra: str) -> list[str]:
    return [
        "witness",
        "--project",
        str(project),
        "--incident",
        str(incident_path),
        "--polluter",
        polluter,
        "--python",
        sys.executable,
        *extra,
    ]


def test_established_witness_exits_zero_and_writes_the_report(
    env_polluter: Path, incident_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report_path = tmp_path / "report.json"
    args = witness_args(env_polluter, incident_file, POLLUTER, "--unsandboxed-local")
    code = main([*args, "--json", str(report_path)])

    assert code == 0
    out = capsys.readouterr().out
    assert "order witness: ESTABLISHED" in out
    assert "target_fail target_fail target_fail" in out
    report = WitnessReport.model_validate_json(report_path.read_text())
    assert report.established
    assert report.seed == 301


def test_harmless_predecessor_exits_one(
    env_polluter: Path, incident_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(witness_args(env_polluter, incident_file, UNRELATED, "--unsandboxed-local"))
    assert code == 1
    assert "order witness: NOT ESTABLISHED" in capsys.readouterr().out


def test_refuses_to_run_without_the_unsandboxed_acknowledgement(
    env_polluter: Path, incident_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(witness_args(env_polluter, incident_file, POLLUTER)) == 2
    assert "--unsandboxed-local" in capsys.readouterr().err


def test_polluter_must_be_a_predecessor(
    env_polluter: Path, incident_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = witness_args(env_polluter, incident_file, VICTIM, "--unsandboxed-local")
    assert main(args) == 2
    assert "predecessor" in capsys.readouterr().err


def test_invalid_manifest_is_rejected(
    env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(incident(order=[VICTIM, POLLUTER])))
    assert main(witness_args(env_polluter, bad, POLLUTER, "--unsandboxed-local")) == 2
    assert "invalid incident manifest" in capsys.readouterr().err


def test_missing_incident_file_is_rejected(
    env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "nope.json"
    assert main(witness_args(env_polluter, missing, POLLUTER, "--unsandboxed-local")) == 2
    assert "cannot read incident" in capsys.readouterr().err


def test_missing_interpreter_is_rejected(
    env_polluter: Path, incident_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = witness_args(env_polluter, incident_file, POLLUTER, "--unsandboxed-local")
    args[args.index("--python") + 1] = str(tmp_path / "no-such-python")
    assert main(args) == 2
    assert "interpreter not found" in capsys.readouterr().err
