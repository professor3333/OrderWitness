from pathlib import Path

from orderwitness.sandbox import LocalRunner
from orderwitness.sandbox.process import MAX_OUTPUT_BYTES
from tests.conftest import GuestInterpreter


def make_project(tmp_path: Path, source: str) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "test_output.py").write_text(source)
    return project


def test_flooded_output_keeps_only_a_bounded_tail(tmp_path: Path, guest: GuestInterpreter) -> None:
    project = make_project(tmp_path, 'def test_floods():\n    assert False, "x" * 1_000_000\n')
    runner = LocalRunner(python=guest.python)

    receipt = runner.run(project, ["test_output.py::test_floods"])

    assert receipt.completed
    assert receipt.exit_code == 1
    assert receipt.output_truncated
    assert len(receipt.output_tail.encode()) <= MAX_OUTPUT_BYTES
    assert "1 failed" in receipt.output_tail  # the summary at the end survives


def test_short_output_is_kept_whole(tmp_path: Path, guest: GuestInterpreter) -> None:
    project = make_project(tmp_path, "def test_quiet():\n    pass\n")
    runner = LocalRunner(python=guest.python)

    receipt = runner.run(project, ["test_output.py::test_quiet"])

    assert not receipt.output_truncated
    assert "1 passed" in receipt.output_tail
