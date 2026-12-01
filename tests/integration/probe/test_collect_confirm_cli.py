import json
from pathlib import Path
from typing import Any

import pytest

from orderwitness.cli import main
from orderwitness.probe.confirm import ConfirmationReport
from tests.conftest import GuestInterpreter
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION


def write_incident(path: Path, order: list[str]) -> Path:
    data: dict[str, Any] = {
        "schema_version": 1,
        "repository": "https://example.invalid/fixtures/env_polluter",
        "revision": "0" * 40,
        "runner": {"python_version": "3.12", "pytest_version": "9.2.0", "hash_seed": "0"},
        "order": order,
        "victim": VICTIM,
        "signature": {
            "phase": "call",
            "exception_type": "builtins.AssertionError",
            "location": VICTIM_LOCATION,
        },
    }
    path.write_text(json.dumps(data))
    return path


def local(project: Path, guest: GuestInterpreter) -> list[str]:
    return [f"--project={project}", "--unsandboxed-local", f"--python={guest.python}"]


def test_collect_prints_node_ids_in_natural_order(
    env_polluter: Path, guest: GuestInterpreter, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["collect", *local(env_polluter, guest)]) == 0
    assert capsys.readouterr().out.splitlines() == [POLLUTER, UNRELATED, VICTIM]


def test_collect_exits_one_on_collection_errors(
    tmp_path: Path, guest: GuestInterpreter, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "test_broken.py").write_text("import module_that_does_not_exist\n")
    assert main(["collect", *local(project, guest)]) == 1
    assert "collection error in test_broken.py" in capsys.readouterr().err


def test_collect_rejects_unsafe_paths(
    env_polluter: Path, guest: GuestInterpreter, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["collect", *local(env_polluter, guest), "../outside"]) == 2
    assert "relative project path" in capsys.readouterr().err


def test_collect_requires_an_isolation_choice(
    env_polluter: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["collect", f"--project={env_polluter}"]) == 2
    assert "--container IMAGE" in capsys.readouterr().err


def test_confirm_reports_a_reproducible_incident(
    env_polluter: Path,
    guest: GuestInterpreter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    incident = write_incident(tmp_path / "incident.json", [POLLUTER, UNRELATED, VICTIM])
    report_path = tmp_path / "confirm.json"
    args = [*local(env_polluter, guest), f"--incident={incident}", f"--json={report_path}"]
    assert main(["confirm", *args]) == 0
    out = capsys.readouterr().out
    assert "incident: CONFIRMED" in out
    assert "captured order:    target_fail target_fail target_fail" in out
    assert ConfirmationReport.model_validate_json(report_path.read_text()).confirmed


def test_confirm_exits_one_when_the_order_does_not_fail(
    env_polluter: Path,
    guest: GuestInterpreter,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    incident = write_incident(tmp_path / "incident.json", [UNRELATED, VICTIM])
    assert main(["confirm", *local(env_polluter, guest), f"--incident={incident}"]) == 1
    assert "incident: NOT CONFIRMED" in capsys.readouterr().out
