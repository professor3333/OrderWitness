import json
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.probe.mechanism import MechanismReport
from tests.conftest import GuestInterpreter
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION


@pytest.fixture
def incident(tmp_path: Path) -> Path:
    path = tmp_path / "incident.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repository": "https://example.invalid/fixtures/env_polluter",
                "revision": "0" * 40,
                "runner": {"python_version": "3.12", "pytest_version": "9.2.0"},
                "order": [POLLUTER, UNRELATED, VICTIM],
                "victim": VICTIM,
                "signature": {
                    "phase": "call",
                    "exception_type": "builtins.AssertionError",
                    "location": VICTIM_LOCATION,
                },
            }
        )
    )
    return path


def verify_args(project: Path, incident: Path, guest: GuestInterpreter, handle: str) -> list[str]:
    return [
        "verify",
        f"--project={project}",
        f"--incident={incident}",
        f"--polluter={POLLUTER}",
        f"--handle={handle}",
        "--unsandboxed-local",
        f"--python={guest.python}",
    ]


def test_supported_mechanism_exits_zero_and_writes_the_report(
    env_polluter: Path,
    incident: Path,
    guest: GuestInterpreter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    report_path = tmp_path / "verify.json"
    args = verify_args(env_polluter, incident, guest, "env:OW_FEATURE_FLAG")
    assert main([*args, f"--json={report_path}"]) == 0
    out = capsys.readouterr().out
    assert "verdict: MECHANISM SUPPORTED" in out
    assert "restore:           pass pass pass" in out
    assert "transfer:          target_fail target_fail target_fail" in out
    report = MechanismReport.model_validate_json(report_path.read_text())
    assert str(report.handle) == "env:OW_FEATURE_FLAG"
    assert '"on"' not in report_path.read_text()


def test_a_wrong_handle_exits_one_with_only_the_order_witness(
    env_polluter: Path,
    incident: Path,
    guest: GuestInterpreter,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(verify_args(env_polluter, incident, guest, "env:OW_UNRELATED_SETTING")) == 1
    assert "verdict: ORDER WITNESS ONLY" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("handle", "message"),
    [("env:GH_TOKEN", "credential"), ("TEST_ENV", "env:NAME"), ("env:OW_SHAM_PLACEBO", "sham")],
)
def test_unsafe_or_malformed_handles_are_rejected(
    env_polluter: Path,
    incident: Path,
    guest: GuestInterpreter,
    capsys: pytest.CaptureFixture[str],
    handle: str,
    message: str,
) -> None:
    assert main(verify_args(env_polluter, incident, guest, handle)) == 2
    assert message in capsys.readouterr().err


def test_rejected_handle_reason_is_concise(
    env_polluter: Path,
    incident: Path,
    guest: GuestInterpreter,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(verify_args(env_polluter, incident, guest, "env:GH_TOKEN")) == 2
    err = capsys.readouterr().err.strip()
    assert (
        err == "ow verify: invalid --handle: name: handle name looks like a credential: 'GH_TOKEN'"
    )
