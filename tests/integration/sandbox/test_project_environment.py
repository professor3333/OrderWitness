from pathlib import Path

import pytest

from orderwitness.sandbox import LocalRunner
from tests.conftest import GuestInterpreter

NODE = "test_setting.py::test_reads_project_setting"


def make_project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "test_setting.py").write_text(
        "import os\n\ndef test_reads_project_setting():\n"
        '    assert os.environ.get("FIXTURE_SETTING") == "on"\n'
    )
    return project


def test_declared_environment_reaches_the_tests(tmp_path: Path, guest: GuestInterpreter) -> None:
    project = make_project(tmp_path)
    runner = LocalRunner(python=guest.python, project_environment={"FIXTURE_SETTING": "on"})
    assert runner.run(project, [NODE]).exit_code == 0


def test_without_the_declaration_the_variable_is_absent(
    tmp_path: Path, guest: GuestInterpreter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FIXTURE_SETTING", "on")  # set on the host only
    assert LocalRunner(python=guest.python).run(make_project(tmp_path), [NODE]).exit_code == 1


@pytest.mark.parametrize("name", ["PYTEST_ADDOPTS", "GH_TOKEN", "PYTHONPATH"])
def test_runner_rejects_unsafe_declarations(guest: GuestInterpreter, name: str) -> None:
    with pytest.raises(ValueError, match=r"credential|reserved"):
        LocalRunner(python=guest.python, project_environment={name: "x"})
