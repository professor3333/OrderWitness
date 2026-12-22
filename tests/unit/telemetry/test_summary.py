"""`ow traces`: a trace file's spans counted and timed, with refusals, repeats and reuse."""

from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.telemetry.export import CONTROLLER, tracing
from orderwitness.telemetry.spans import span
from orderwitness.telemetry.summary import nearest_rank, render, summarize_trace
from tests.unit.controller.test_traced_job import two_key_job


class GuestFailedError(RuntimeError):
    pass


def test_a_traced_job_is_counted_by_span_and_by_what_it_paid(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER):
        report = two_key_job(tmp_path)
    summary = summarize_trace(path.read_text().splitlines())
    counts = {stats.name: stats.count for stats in summary.stats()}
    assert counts == {
        "ow.context_pack": 3,
        "ow.decision": 3,
        "ow.job": 1,
        "ow.model_request": 3,
        "ow.replay": 6,
        "ow.tool": len(report.steps),
        "ow.validation": 3,
    }
    assert summary.services == {CONTROLLER: summary.spans}
    assert len(summary.traces) == 1
    assert summary.decisions == {"paid": 3}
    assert summary.replays == {"paid": 6}
    assert summary.tools == {"calls": len(report.steps)}
    assert summary.transitions == {
        ("queued", "preparing"): 1,
        ("preparing", "exploring"): 1,
        ("exploring", "verifying"): 1,
    }
    lines = render(summary, "trace.jsonl")
    assert lines[0] == f"trace.jsonl: 1 trace, {summary.spans} spans ({CONTROLLER} {summary.spans})"
    assert lines[1] == "span              count  errors    p50 ms    p95 ms"
    assert lines[2].startswith("ow.context_pack       3       0")
    assert "decisions: 3 paid, 0 from the record, 0 refused" in lines
    assert f"tool calls: {len(report.steps)}, 0 repeated, 0 not dispatched" in lines
    assert "replays: 6 paid, 0 from the record" in lines
    assert (
        "transitions: exploring -> verifying 1, preparing -> exploring 1, queued -> preparing 1"
        in lines
    )


def test_a_replayed_job_is_counted_as_answered_from_the_record(tmp_path: Path) -> None:
    two_key_job(tmp_path)
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER):
        two_key_job(tmp_path, replay=True)
    summary = summarize_trace(path.read_text().splitlines())
    assert summary.decisions == {"from the record": 3}
    assert summary.replays == {"from the record": 6}
    assert not summary.transitions


def test_a_line_cut_short_is_counted_and_left_out(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER), span("ow.job"):
        pass
    whole = path.read_text()
    lines = [whole, "", whole[: len(whole) // 2]]
    summary = summarize_trace(lines)
    assert (summary.spans, summary.unreadable) == (1, 1)
    assert "unreadable lines: 1, left out" in render(summary, "t")


def test_errors_are_counted_by_span_and_type(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER), span("ow.job"):
        for _ in range(2):
            with pytest.raises(GuestFailedError), span("ow.trial"):
                raise GuestFailedError
    summary = summarize_trace(path.read_text().splitlines())
    assert {s.name: s.errors for s in summary.stats()} == {"ow.job": 0, "ow.trial": 2}
    assert "errors: GuestFailedError 2" in render(summary, "t")


@pytest.mark.parametrize(
    ("values", "p50", "p95"),
    [([7.0], 7.0, 7.0), ([float(n) for n in range(20, 0, -1)], 10.0, 19.0), ([1.0, 9.0], 1.0, 9.0)],
)
def test_percentiles_are_nearest_rank(values: list[float], p50: float, p95: float) -> None:
    assert (nearest_rank(values, 50), nearest_rank(values, 95)) == (p50, p95)


def test_ow_traces_prints_the_summary_and_refuses_a_missing_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER):
        two_key_job(tmp_path)
    assert main(["traces", str(path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith(f"{path}: 1 trace, ")
    assert "replays: 6 paid, 0 from the record" in out
    assert main(["traces", str(tmp_path / "none.jsonl")]) == 2
    assert "cannot read the trace file" in capsys.readouterr().err
    empty = tmp_path / "empty.jsonl"
    empty.write_text("")
    assert main(["traces", str(empty)]) == 0
    assert capsys.readouterr().out == f"{empty}: 0 traces, 0 spans\n"
