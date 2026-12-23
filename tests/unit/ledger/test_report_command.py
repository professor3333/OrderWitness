"""``ow report``: a period of a ledger read by the wall clock, never changed (ADR 0047)."""

import hashlib
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.ledger.report import Concern, Report
from orderwitness.ledger.store import Ledger
from tests.unit.ledger.test_backup_command import wall_clock
from tests.unit.ledger.test_status import a_ledger


def test_ow_report_names_what_needs_attention_and_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    done, open_ = a_ledger(path, wall_clock(ago_ms=600_000))
    assert main(["report", "--ledger", str(path)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("Operating report: the 24 hours to ")
    assert "  runs: 1 closed, 1 exploring" in lines
    assert "  leases: 0 live; 1 ended with attempts in flight" in lines
    assert "  runs: 2 admitted; closed: 1 cancelled" in lines
    attention = lines[lines.index("Needs attention (3)") + 1 : lines.index("Not measured here:")]
    assert len(attention) == 3
    assert attention[0].startswith(f"  - run {open_} is exploring, its lease ended ")
    assert attention[0].endswith(", with 1 attempt dispatched")
    assert attention[1] == (
        f"  - run {done} lost 1 attempt, charged at the worst case: 1 replay, 1 tool call"
    )
    assert attention[2] == f"  - run {done}: 1 committed attempt with no receipt beside it"


def test_ow_report_writes_the_report_as_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, wall_clock(ago_ms=600_000))
    out = tmp_path / "out" / "report.json"
    out.parent.mkdir()
    assert main(["report", "--ledger", str(path), "--hours", "1", "--json", str(out)]) == 1
    report = Report.model_validate_json(out.read_text(encoding="utf-8"))
    assert report.hours == 1
    assert [item.concern for item in report.attention] == [
        Concern.LEASE_EXPIRED,
        Concern.ATTEMPT_LOST,
        Concern.RECEIPT_MISSING,
    ]
    assert capsys.readouterr().out.startswith("Operating report: the 1 hour to ")


def test_ow_report_changes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "ledger.db"
    a_ledger(path, wall_clock(ago_ms=600_000))
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    main(["report", "--ledger", str(path)])
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ledger.db"]


def test_ow_report_exits_0_when_nothing_needs_attention(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "ledger.db"
    with Ledger.open(path):
        pass
    assert main(["report", "--ledger", str(path)]) == 0
    assert "Nothing needs attention" in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--ledger", "{dir}/missing.db"], "missing.db is not a ledger: there is no such file"),
        (["--ledger", "{dir}/ledger.db", "--hours", "0"], "--hours must be at least 1"),
    ],
)
def test_ow_report_refuses_what_it_cannot_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], args: list[str], message: str
) -> None:
    a_ledger(tmp_path / "ledger.db", wall_clock(ago_ms=600_000))
    filled = [arg.replace("{dir}", str(tmp_path)) for arg in args]
    assert main(["report", *filled]) == 2
    assert message in capsys.readouterr().err
