"""Tests that read ``sys.argv`` never see the recorder, and in a captured replay see only pytest."""

import json
from pathlib import Path

import pytest

from orderwitness.sandbox import LocalRunner
from tests.conftest import GuestInterpreter
from tests.integration.recorder.conftest import RunRecorded

SHOWS_ARGV = {
    "conftest.py": """
        import json
        import sys

        with open("conftest-argv.json", "w") as out:
            json.dump(sys.argv[1:], out)
    """,
    "test_argv.py": """
        import json
        import sys

        def test_writes_what_it_sees():
            with open("argv.json", "w") as out:
                json.dump(sys.argv[1:], out)
    """,
}
PARSES = """import argparse


def test_defaults():
    parser = argparse.ArgumentParser()
    parser.add_argument("--level", default="info")
    assert parser.parse_args().level == "info"
"""


@pytest.mark.parametrize("name", ["conftest-argv.json", "argv.json"])
def test_recording_leaves_only_the_jobs_own_arguments(
    run_recorded: RunRecorded, tmp_path: Path, name: str
) -> None:
    run = run_recorded(SHOWS_ARGV, "-v", "test_argv.py")
    assert run.returncode == 0, run.output
    seen = json.loads((tmp_path / "project" / name).read_text())
    project = tmp_path / "project"
    kept = ["-p", "no:cacheprovider", f"--rootdir={project}", "-v", "test_argv.py"]
    assert seen == kept


def test_options_given_as_two_tokens_are_removed_with_their_values(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    events = tmp_path / "separate.jsonl"
    run = run_recorded(SHOWS_ARGV, "--ow-events", str(events), "-v", record=False)
    assert run.returncode == 0, run.output
    seen = json.loads((tmp_path / "project" / "argv.json").read_text())
    assert seen[-1] == "-v"
    assert not any("ow" in token.split("=")[0] or token == str(events) for token in seen[3:])
    assert events.exists()


def test_without_recording_the_command_line_is_untouched(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    assert run_recorded(SHOWS_ARGV, record=False).returncode == 0
    assert "ow_recorder" in json.loads((tmp_path / "project" / "argv.json").read_text())


@pytest.mark.parametrize(("bare", "passes"), [(True, True), (False, False)])
def test_a_test_that_parses_arguments_replays_with_a_bare_command_line_only(
    guest: GuestInterpreter, tmp_path: Path, bare: bool, passes: bool
) -> None:
    """False is how incidents made before ADR 0051 still replay."""
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    (tmp_path / "test_cli.py").write_text(PARSES)
    runner = LocalRunner(python=guest.python, bare_command_line=bare)
    receipt = runner.run(tmp_path, ["test_cli.py::test_defaults"])
    assert receipt.completed
    assert (receipt.exit_code == 0) is passes
