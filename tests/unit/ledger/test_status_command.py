"""``ow status``: a ledger read by the wall clock, and never changed."""

import hashlib
from pathlib import Path

import pytest

from orderwitness.cli import main
from tests.unit.ledger.test_backup_command import wall_clock
from tests.unit.ledger.test_status import a_ledger


def test_ow_status_lists_every_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "ledger.db"
    done, open_ = a_ledger(path, wall_clock(ago_ms=600_000))
    assert main(["status", "--ledger", str(path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "2 runs"
    assert lines[1].startswith(f"  {done}  closed as cancelled; 1 of 3 replays")
    assert lines[2].startswith(f"  {open_}  exploring; worker-a's lease ended ")


def test_ow_status_shows_one_run_and_its_events(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    _, open_ = a_ledger(path, wall_clock(ago_ms=600_000))
    assert main(["status", "--ledger", str(path), open_]) == 0
    shown = capsys.readouterr().out.splitlines()
    assert shown[0].startswith(f"run {open_}: exploring; worker-a's lease ended ")
    assert shown[-1].startswith("  in flight: probe p-3, dispatched ")
    assert main(["status", "--ledger", str(path), open_, "--events"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[: len(shown)] == shown
    events = lines[len(shown) :]
    assert events[0] == "  events:"
    assert [line.split("  ")[-2:] for line in events[1:]][-2:] == [
        ["reserved", "probe p-3, worst case 1 replay, 1 tool call"],
        ["dispatched", "p-3"],
    ]
    assert len(events) == 1 + 6


def test_ow_status_changes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "ledger.db"
    done, _ = a_ledger(path, wall_clock(ago_ms=600_000))
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    assert main(["status", "--ledger", str(path), done, "--events"]) == 0
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ledger.db"]


def test_ow_status_lists_the_stored_deliveries(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, wall_clock(ago_ms=600_000))
    assert main(["status", "--ledger", str(path), "--deliveries"]) == 0
    assert capsys.readouterr().out == "no deliveries\n"
    assert main(["status", "run-1", "--ledger", str(path), "--deliveries"]) == 2
    assert "give no run" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--ledger", "{dir}/missing.db"], "missing.db is not a ledger: there is no such file"),
        (["--ledger", "{dir}/ledger.db", "rnone"], "there is no run rnone in "),
        (["--ledger", "{dir}/ledger.db", "--events"], "--events needs a run"),
    ],
)
def test_ow_status_refuses_what_it_cannot_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], args: list[str], message: str
) -> None:
    a_ledger(tmp_path / "ledger.db", wall_clock(ago_ms=600_000))
    argv = ["status", *(arg.format(dir=tmp_path) for arg in args)]
    assert main(argv) == 2
    error = capsys.readouterr().err
    assert error.startswith("ow status: ")
    assert message in error
    assert not (tmp_path / "missing.db").exists()
