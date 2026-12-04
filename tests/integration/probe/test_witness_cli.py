import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from orderwitness.cli import main
from orderwitness.probe.witness import WitnessReport
from tests.conftest import GuestInterpreter
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION

BuildArgs = Callable[..., list[str]]


def incident(guest: GuestInterpreter, **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema_version": 1,
        "repository": "https://example.invalid/fixtures/env_polluter",
        "revision": "0" * 40,
        "runner": {
            "python_version": guest.python_version,
            "pytest_version": guest.pytest_version,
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
def incident_file(tmp_path: Path, guest: GuestInterpreter) -> Path:
    path = tmp_path / "incident.json"
    path.write_text(json.dumps(incident(guest)))
    return path


@pytest.fixture
def witness_args(guest: GuestInterpreter) -> BuildArgs:
    def build(project: Path, incident_path: Path, polluter: str, *extra: str) -> list[str]:
        return [
            "witness",
            "--project",
            str(project),
            "--incident",
            str(incident_path),
            "--polluter",
            polluter,
            "--python",
            str(guest.python),
            *extra,
        ]

    return build


def test_established_witness_exits_zero_and_writes_the_report(
    env_polluter: Path,
    incident_file: Path,
    tmp_path: Path,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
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
    env_polluter: Path,
    incident_file: Path,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(witness_args(env_polluter, incident_file, UNRELATED, "--unsandboxed-local"))
    assert code == 1
    assert "order witness: NOT ESTABLISHED" in capsys.readouterr().out


def test_refuses_to_run_without_the_unsandboxed_acknowledgement(
    env_polluter: Path,
    incident_file: Path,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(witness_args(env_polluter, incident_file, POLLUTER)) == 2
    assert "--unsandboxed-local" in capsys.readouterr().err


def test_polluter_must_be_a_predecessor(
    env_polluter: Path,
    incident_file: Path,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(witness_args(env_polluter, incident_file, VICTIM, "--unsandboxed-local")) == 2
    assert "predecessor" in capsys.readouterr().err


def test_invalid_manifest_is_rejected(
    env_polluter: Path,
    tmp_path: Path,
    guest: GuestInterpreter,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(incident(guest, order=[VICTIM, POLLUTER])))
    assert main(witness_args(env_polluter, bad, POLLUTER, "--unsandboxed-local")) == 2
    assert "invalid incident manifest" in capsys.readouterr().err


def test_missing_incident_file_is_rejected(
    env_polluter: Path,
    tmp_path: Path,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing = tmp_path / "nope.json"
    assert main(witness_args(env_polluter, missing, POLLUTER, "--unsandboxed-local")) == 2
    assert "cannot read incident" in capsys.readouterr().err


def test_missing_interpreter_is_rejected(
    env_polluter: Path,
    incident_file: Path,
    tmp_path: Path,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = witness_args(env_polluter, incident_file, POLLUTER, "--unsandboxed-local")
    args[args.index("--python") + 1] = str(tmp_path / "no-such-python")
    assert main(args) == 2
    assert "interpreter not found" in capsys.readouterr().err


def test_isolation_modes_are_mutually_exclusive(
    env_polluter: Path, incident_file: Path, witness_args: BuildArgs
) -> None:
    args = witness_args(env_polluter, incident_file, POLLUTER, "--unsandboxed-local")
    with pytest.raises(SystemExit) as excinfo:
        main([*args, "--container", "some-image"])
    assert excinfo.value.code == 2


def test_refusal_names_both_isolation_modes(
    env_polluter: Path,
    incident_file: Path,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(witness_args(env_polluter, incident_file, POLLUTER)) == 2
    err = capsys.readouterr().err
    assert "--container IMAGE" in err
    assert "--unsandboxed-local" in err


def test_local_mode_needs_an_interpreter(
    env_polluter: Path,
    incident_file: Path,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = witness_args(env_polluter, incident_file, POLLUTER, "--unsandboxed-local")
    position = args.index("--python")
    del args[position : position + 2]
    assert main(args) == 2
    assert "needs --python" in capsys.readouterr().err


def test_invalid_manifest_lists_each_field_without_pydantic_boilerplate(
    env_polluter: Path,
    tmp_path: Path,
    guest: GuestInterpreter,
    witness_args: BuildArgs,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(incident(guest, revision="abc", victim=" padded")))
    assert main(witness_args(env_polluter, bad, POLLUTER, "--unsandboxed-local")) == 2
    err = capsys.readouterr().err
    assert "  - revision: must be a full 40-character lowercase git SHA" in err
    assert "  - victim: node ID must not be padded or start with '-'" in err
    assert "errors.pydantic.dev" not in err
    assert "input_value" not in err
