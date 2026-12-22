"""``ow backup`` and ``ow restore``, on ledgers kept by the wall clock (ADR 0028)."""

import time
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.ledger.records import RunPhase
from orderwitness.ledger.store import Ledger
from orderwitness.models.enums import Verdict
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_backup import a_ledger


def wall_clock(ago_ms: int) -> FakeClock:
    return FakeClock(time.time_ns() // 1_000_000 - ago_ms)


def test_ow_backup_then_ow_restore_closes_the_run_its_worker_left(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    done, open_ = a_ledger(path, wall_clock(ago_ms=600_000))
    assert main(["backup", "--ledger", str(path), "--to", str(tmp_path / "backup")]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith(f"backed up {path} to {tmp_path / 'backup'} as of ")
    assert lines[0].endswith(": 2 runs, 3 attempts, 16 events")
    assert lines[1:] == [
        "  stored: 2 receipts, 0 decisions, 1 frozen claims;"
        " each one the ledger committed has its digest",
        "  1 runs could still spend; ow restore cancels them in the restored copy",
    ]
    restored = tmp_path / "restored.db"
    assert main(["restore", str(tmp_path / "backup"), "--ledger", str(restored)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith(f"restored {restored} from {tmp_path / 'backup'}, a backup as of ")
    assert lines[1].startswith(f"  run {open_} closed as cancelled; cancellation requested ")
    assert ": restored from a backup taken at " in lines[1]
    assert lines[2] == (
        "    left open: 0 reserved, released; 0 dispatched, committed from receipts;"
        " 1 dispatched, charged in full"
    )
    with Ledger.open(restored) as copy:
        assert copy.run(open_).verdict is Verdict.CANCELLED
        assert copy.run(done).phase is RunPhase.VERIFYING


def test_ow_restore_reports_a_run_whose_lease_has_not_ended(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    _, open_ = a_ledger(path, wall_clock(ago_ms=0))
    assert main(["backup", "--ledger", str(path), "--to", str(tmp_path / "backup")]) == 0
    restored = tmp_path / "restored.db"
    assert main(["restore", str(tmp_path / "backup"), "--ledger", str(restored)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[-4].startswith(f"  run {open_}: cancellation requested ")
    assert lines[-3].startswith("    worker-b holds the run until ")
    assert lines[-1] == f"    ow cancel --ledger {restored} {open_}"


def test_ow_restore_of_a_ledger_with_no_open_run_changes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    with Ledger.open(path):
        pass
    assert main(["backup", "--ledger", str(path), "--to", str(tmp_path / "backup")]) == 0
    restored = tmp_path / "restored.db"
    assert main(["restore", str(tmp_path / "backup"), "--ledger", str(restored)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == "  no run could still spend; every run is as the backup holds it"


def test_the_commands_refuse_what_they_cannot_do(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, wall_clock(ago_ms=600_000))
    (tmp_path / "taken").mkdir()
    (tmp_path / "not-a-ledger.db").write_text("plain text")
    refused = {
        ("backup", "--ledger", str(path), "--to", str(tmp_path / "taken")): (
            f"ow backup: {tmp_path / 'taken'} already exists; a backup never overwrites"
        ),
        ("backup", "--ledger", str(tmp_path / "missing.db"), "--to", str(tmp_path / "b")): (
            f"ow backup: no ledger at {tmp_path / 'missing.db'}"
        ),
        ("restore", str(tmp_path / "taken"), "--ledger", str(tmp_path / "r.db")): (
            f"ow restore: {tmp_path / 'taken'} holds no MANIFEST.json, so it is not a whole backup"
        ),
    }
    for argv, message in refused.items():
        assert main(list(argv)) == 2
        assert capsys.readouterr().err.splitlines() == [message]
    stray = ["backup", "--ledger", str(tmp_path / "not-a-ledger.db"), "--to", str(tmp_path / "x")]
    assert main(stray) == 2
    assert capsys.readouterr().err.startswith(
        f"ow backup: {tmp_path / 'not-a-ledger.db'} cannot be copied as a ledger: "
    )
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "ledger.db",
        "ledger.db.receipts",
        "ledger.db.submissions",
        "not-a-ledger.db",
        "taken",
    ]
