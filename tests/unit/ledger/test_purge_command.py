"""``ow purge``: guest output listed, then removed, once its replay settled long enough ago."""

import hashlib
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.ledger.metered import ReceiptStore
from orderwitness.ledger.purge import DAY_MS
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.test_backup_command import wall_clock
from tests.unit.ledger.test_guest_output import PrintingRunner
from tests.unit.ledger.test_metered import metered, search, started
from tests.unit.ledger.test_purge import StoreBeforeOutputsWereKeptApart, searched


def a_ledger(path: Path) -> tuple[list[Path], list[Path]]:
    """One run searched eight days ago and one a day ago; return each run's output files."""
    clock = wall_clock(ago_ms=8 * DAY_MS)
    store = ReceiptStore(Path(f"{path}.receipts"))
    with Ledger.open(path, clock=clock) as ledger:
        old = searched(ledger, store, "job-1")
        clock.advance(7 * DAY_MS)
        new = searched(ledger, store, "job-2")
        return (
            [store.output_path(a.key) for a in ledger.attempts(old)],
            [store.output_path(a.key) for a in ledger.attempts(new)],
        )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_ow_purge_lists_old_output_then_removes_it_with_remove(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    old, new = a_ledger(path)
    size = sum(p.stat().st_size for p in old)
    before = sha256(path)
    assert main(["purge", "--ledger", str(path)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        f"{len(old)} guest outputs ({size} B) from replays settled at least 7 days ago",
        f"kept: {len(new)} younger ones",
        "next: remove them with",
        f"  ow purge --ledger {path} --days 7 --remove",
    ]
    assert all(p.is_file() for p in old + new)
    assert main(["purge", "--ledger", str(path), "--remove"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"{len(old)} guest outputs ({size} B) from replays settled at least 7 days ago",
        f"  removed {len(old)}",
        f"kept: {len(new)} younger ones",
    ]
    assert not any(p.exists() for p in old)
    assert all(p.is_file() for p in new)
    assert main(["purge", "--ledger", str(path), "--remove"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "no guest output from a replay settled at least 7 days ago",
        f"kept: {len(new)} younger ones",
    ]
    assert sha256(path) == before


def test_ow_purge_with_no_days_takes_all_of_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    old, new = a_ledger(path)
    assert main(["purge", "--ledger", str(path), "--days", "0", "--remove"]) == 0
    assert capsys.readouterr().out.splitlines()[1] == f"  removed {len(old) + len(new)}"
    assert not any(p.exists() for p in old + new)


def test_ow_purge_counts_older_receipts_that_hold_their_output_and_leaves_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    older = StoreBeforeOutputsWereKeptApart(Path(f"{path}.receipts"))
    with Ledger.open(path, clock=wall_clock(ago_ms=DAY_MS)) as ledger:
        lease = started(ledger)
        search(metered(PrintingRunner(), ledger, older, lease, lease.run_id))
        count = len(ledger.attempts(lease.run_id))
    before = sorted(p.read_bytes() for p in older.directory.iterdir())
    assert main(["purge", "--ledger", str(path), "--days", "0", "--remove"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "no guest output from a replay settled so far",
        f"{count} older receipts hold their output inside, so they were left alone: removing "
        "the output would break the digest the ledger committed",
    ]
    assert sorted(p.read_bytes() for p in older.directory.iterdir()) == before


def test_ow_purge_of_a_ledger_without_receipts_creates_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    with Ledger.open(path, clock=wall_clock(ago_ms=0)):
        pass
    assert main(["purge", "--ledger", str(path), "--days", "1"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "no guest output from a replay settled at least 1 day ago"
    ]
    assert not Path(f"{path}.receipts").exists()


def test_ow_purge_refuses_a_negative_retention_and_a_missing_ledger(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path)
    assert main(["purge", "--ledger", str(path), "--days", "-1"]) == 2
    assert "--days cannot be negative" in capsys.readouterr().err
    assert main(["purge", "--ledger", str(tmp_path / "none.db")]) == 2
    assert "none.db" in capsys.readouterr().err
