"""`ow capture`: one recorded run in, one incident file out, or the reason there is none."""

import json
from pathlib import Path

import pytest

from orderwitness.cli import main
from tests.unit.intake.test_capture import (
    REPOSITORY,
    REVISION,
    A,
    B,
    V,
    W,
    fails,
    passes,
    run,
    skips,
)


def capture(tmp_path: Path, raw: bytes, *extra: str) -> tuple[list[str], Path]:
    events = tmp_path / "events.jsonl"
    events.write_bytes(raw)
    out = tmp_path / "incident.json"
    return [
        "capture",
        f"--events={events}",
        f"--repository={REPOSITORY}",
        f"--revision={REVISION}",
        f"--out={out}",
        *extra,
    ], out


def test_it_writes_the_captured_incident_and_says_what_it_left_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv, out = capture(tmp_path, run(passes(A), fails(V), passes(V), fails(W)))
    assert main(argv) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == (
        f"captured: {V} failed in call with builtins.AssertionError at tests/test_m.py:7,"
        " after 1 test"
    )
    assert lines[1] == f"  2 tests ran; {V} ran again, which ended the order"
    written = json.loads(out.read_text())
    assert written["order"] == [A, V]
    assert written["provenance"] == "captured"
    assert lines[2].startswith(f"  wrote {out} (incident ")


def test_no_incident_is_exit_1_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv, out = capture(tmp_path, run(passes(A), skips(B), fails(V), fails(W)))
    assert main(argv) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("no incident, predecessor_not_clean: 1 of the 2 tests before")
    assert lines[1] == "  4 tests ran; 1 later failure left out"
    assert not out.exists()


@pytest.mark.parametrize(
    ("flag", "value", "message"),
    [
        ("--repository", "git@host:o/r", "--repository 'git@host:o/r': "),
        ("--revision", "abc123", "--revision 'abc123': "),
    ],
)
def test_a_bad_repository_or_revision_is_an_input_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flag: str, value: str, message: str
) -> None:
    argv, _ = capture(tmp_path, run(passes(A), fails(V)), f"{flag}={value}")
    assert main(argv) == 2
    assert message in capsys.readouterr().err


def test_a_missing_stream_is_an_input_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv, _ = capture(tmp_path, b"")
    (tmp_path / "events.jsonl").unlink()
    assert main(argv) == 2
    assert "cannot read" in capsys.readouterr().err
