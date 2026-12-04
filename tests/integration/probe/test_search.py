import textwrap
from pathlib import Path

import pytest

from orderwitness.models import FailureSignature, Phase
from orderwitness.probe.search import SearchReport, SearchStatus, search_polluter
from orderwitness.sandbox import LocalRunner
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION


def target(location: str) -> FailureSignature:
    return FailureSignature(
        phase=Phase.CALL, exception_type="builtins.AssertionError", location=location
    )


def make_project(tmp_path: Path, files: dict[str, str]) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    for name, source in files.items():
        (project / name).write_text(textwrap.dedent(source))
    return project


WIDE = {
    "test_wide.py": "import os\n\n"
    + "".join(f"def test_unrelated_{i:02d}():\n    assert True\n\n" for i in range(12))
    + 'def test_sets_mode():\n    os.environ["OW_SEARCH_MODE"] = "on"\n\n'
    + 'def test_expects_no_mode():\n    assert "OW_SEARCH_MODE" not in os.environ\n'
}
WIDE_LOCATION = "test_wide.py:" + str(WIDE["test_wide.py"].count("\n"))
WIDE_ORDER = [f"test_wide.py::test_unrelated_{i:02d}" for i in range(12)]
WIDE_ORDER.insert(7, "test_wide.py::test_sets_mode")
WIDE_ORDER.append("test_wide.py::test_expects_no_mode")

INTERACTION = {
    "settings.py": "enabled = False\n",
    "test_pair.py": """
        import os

        import settings

        def test_sets_env():
            os.environ["OW_SEARCH_A"] = "on"

        def test_unrelated_one():
            pass

        def test_sets_module_flag():
            settings.enabled = True

        def test_unrelated_two():
            pass

        def test_needs_both_channels_off():
            assert not (os.environ.get("OW_SEARCH_A") and settings.enabled)
    """,
}


def test_finds_the_polluter_in_the_fixture_order(runner: LocalRunner, env_polluter: Path) -> None:
    report = search_polluter(
        runner, env_polluter, [POLLUTER, UNRELATED, VICTIM], target(VICTIM_LOCATION)
    )
    assert report.status is SearchStatus.POLLUTER_FOUND
    assert report.polluter == POLLUTER
    assert len(report.probes) <= 4


def test_finds_a_polluter_hidden_among_twelve_unrelated_tests(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(tmp_path, WIDE)
    report = search_polluter(runner, project, WIDE_ORDER, target(WIDE_LOCATION))
    assert report.status is SearchStatus.POLLUTER_FOUND
    assert report.polluter == "test_wide.py::test_sets_mode"
    assert len(report.probes) <= 12


def test_reports_an_interaction_when_two_tests_are_both_needed(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(tmp_path, INTERACTION)
    order = [
        "test_pair.py::test_sets_env",
        "test_pair.py::test_unrelated_one",
        "test_pair.py::test_sets_module_flag",
        "test_pair.py::test_unrelated_two",
        "test_pair.py::test_needs_both_channels_off",
    ]
    report = search_polluter(runner, project, order, target("test_pair.py:19"))
    assert report.status is SearchStatus.INTERACTION
    assert report.minimal == ("test_pair.py::test_sets_env", "test_pair.py::test_sets_module_flag")
    assert report.polluter is None


def test_an_order_that_does_not_fail_is_not_reproducible(
    runner: LocalRunner, env_polluter: Path
) -> None:
    report = search_polluter(runner, env_polluter, [UNRELATED, VICTIM], target(VICTIM_LOCATION))
    assert report.status is SearchStatus.NOT_REPRODUCIBLE
    assert len(report.probes) == 1


def test_a_victim_that_fails_alone_is_not_order_dependent(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(
        tmp_path,
        {"test_always.py": "def test_first():\n    pass\n\ndef test_always():\n    assert False\n"},
    )
    order = ["test_always.py::test_first", "test_always.py::test_always"]
    report = search_polluter(runner, project, order, target("test_always.py:5"))
    assert report.status is SearchStatus.VICTIM_FAILS_ALONE


def test_a_small_budget_stops_with_a_reproducing_prefix(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(tmp_path, WIDE)
    report = search_polluter(runner, project, WIDE_ORDER, target(WIDE_LOCATION), budget=3)
    assert report.status is SearchStatus.BUDGET_EXHAUSTED
    assert len(report.probes) == 3
    assert "test_wide.py::test_sets_mode" in report.minimal


def test_report_round_trips_and_validates_its_inputs(
    runner: LocalRunner, env_polluter: Path
) -> None:
    report = search_polluter(runner, env_polluter, [POLLUTER, VICTIM], target(VICTIM_LOCATION))
    assert SearchReport.model_validate_json(report.model_dump_json()) == report
    with pytest.raises(ValueError, match="predecessor"):
        search_polluter(runner, env_polluter, [VICTIM], target(VICTIM_LOCATION))
    with pytest.raises(ValueError, match="budget"):
        search_polluter(runner, env_polluter, [POLLUTER, VICTIM], target(VICTIM_LOCATION), budget=1)
