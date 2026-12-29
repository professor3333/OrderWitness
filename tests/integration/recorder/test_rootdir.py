"""Node IDs start at the root the runner names, also under a pytest without ``--rootdir``."""

from __future__ import annotations

from pathlib import Path

from tests.integration.recorder.conftest import RunRecorded

NESTED = {
    # Without --rootdir, pytest takes the directory of this file as the root.
    "suite/pytest.ini": "[pytest]\npython_functions = check_*\n",
    "suite/test_nested.py": """
        def check_it():
            pass
    """,
}


def test_the_named_root_wins_over_the_directory_of_the_ini_file(run_recorded: RunRecorded) -> None:
    run = run_recorded(NESTED, "suite")
    assert run.returncode == 0, run.output
    [collected] = run.of_type("collection")
    assert collected["selected"] == ["suite/test_nested.py::check_it"]


def test_a_root_that_does_not_exist_ends_the_run(run_recorded: RunRecorded, tmp_path: Path) -> None:
    missing = tmp_path / "missing"
    run = run_recorded(NESTED, f"--rootdir={missing}")
    assert run.returncode != 0
    assert not run.of_type("collection")
    assert str(missing) in run.output


def test_the_ini_file_pytest_found_still_applies(run_recorded: RunRecorded) -> None:
    """The root changes the node IDs only: ``check_*`` comes from ``suite/pytest.ini``."""
    run = run_recorded(NESTED, "suite")
    assert run.returncode == 0, run.output
    assert [e["nodeid"] for e in run.of_type("phase") if e["when"] == "call"] == [
        "suite/test_nested.py::check_it"
    ]
