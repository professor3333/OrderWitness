"""The recorder names the project directories its interpreter started with, and only those."""

from pathlib import Path

from orderwitness.recorder import GUEST_PLUGIN_DIR, PLUGIN_MODULE
from orderwitness.recorder.events import SessionStart, parse_events
from tests.integration.recorder.conftest import RunRecorded

SUITE = {
    "src/package.py": "VALUE = 1\n",
    "lib/other.py": "VALUE = 2\n",
    "tests/conftest.py": "",
    "tests/test_package.py": """
        import package

        def test_value():
            assert package.VALUE == 1
    """,
}


def roots(raw: bytes) -> tuple[str, ...]:
    start = parse_events(raw)[0]
    assert isinstance(start, SessionStart)
    return start.source_roots


def test_starting_directories_inside_the_project_are_named_in_order(
    run_recorded: RunRecorded,
) -> None:
    run = run_recorded(SUITE, starting_path=["src", "lib", "src"])
    assert run.returncode == 0, run.output
    assert roots(run.raw) == ("src", "lib")


def test_directories_pytest_adds_itself_are_not_named(run_recorded: RunRecorded) -> None:
    """pytest puts tests/ on the path for its conftest, and does so again in every replay."""
    run = run_recorded({**SUITE, "tests/test_package.py": "def test_ok():\n    pass\n"})
    assert run.returncode == 0, run.output
    assert roots(run.raw) == ()
    assert "source_roots" not in run.events[0]


def test_packages_missing_and_outside_directories_are_not_named(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    packages = ".venv/lib/python3/site-packages"
    files = {**SUITE, f"{packages}/installed.py": ""}
    run = run_recorded(files, starting_path=[packages, "missing", str(outside), ".", "src"])
    assert run.returncode == 0, run.output
    assert roots(run.raw) == ("src",)


def test_a_recorder_kept_inside_the_project_does_not_name_its_own_directory(
    run_recorded: RunRecorded,
) -> None:
    recorder = (GUEST_PLUGIN_DIR / f"{PLUGIN_MODULE}.py").read_text(encoding="utf-8")
    files = {**SUITE, f".ow/{PLUGIN_MODULE}.py": recorder}
    run = run_recorded(files, recorder=".ow", starting_path=["src"])
    assert run.returncode == 0, run.output
    assert roots(run.raw) == ("src",)
