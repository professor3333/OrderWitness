"""State interventions applied by the recorder at the victim's boundary."""

import json
from pathlib import Path
from typing import Any

import pytest

from orderwitness.recorder.events import InterventionEvent, parse_events
from tests.integration.recorder.conftest import RecordedRun, RunRecorded

PROJECT = {
    "test_flag.py": """
        import os

        def test_sets_flag():
            os.environ["FEATURE_FLAG"] = "on"

        def test_expects_absent():
            assert "FEATURE_FLAG" not in os.environ

        def test_expects_on():
            assert os.environ.get("FEATURE_FLAG") == "on"

        def test_expects_base():
            assert os.environ.get("FEATURE_FLAG") == "base"
    """
}
SETS = "test_flag.py::test_sets_flag"
ABSENT = "test_flag.py::test_expects_absent"
ON = "test_flag.py::test_expects_on"
BASE = "test_flag.py::test_expects_base"


def run_with(run_recorded: RunRecorded, tmp_path: Path, order: list[str], spec: Any) -> RecordedRun:
    order_file = tmp_path / "order.txt"
    order_file.write_text("".join(f"{nodeid}\n" for nodeid in order))
    spec_file = tmp_path / "intervention.json"
    spec_file.write_text(json.dumps(spec))
    return run_recorded(PROJECT, f"--ow-order={order_file}", f"--ow-intervention={spec_file}")


def state_file(tmp_path: Path, present: bool, value: str | None = None) -> str:
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"present": present, "value": value}))
    return str(path)


def restore(name: str, node: str) -> dict[str, Any]:
    return {"mode": "restore", "kind": "env", "name": name, "node": node}


def transfer(node: str, path: str) -> dict[str, Any]:
    return {
        "mode": "transfer",
        "kind": "env",
        "name": "FEATURE_FLAG",
        "node": node,
        "state_path": path,
    }


def test_restore_puts_back_the_absent_state_before_the_victim(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    run = run_with(run_recorded, tmp_path, [SETS, ABSENT], restore("FEATURE_FLAG", ABSENT))
    assert run.returncode == 0
    (event,) = run.of_type("intervention")
    assert event == {
        "event": "intervention",
        "seq": event["seq"],
        "mode": "restore",
        "kind": "env",
        "name": "FEATURE_FLAG",
        "node": ABSENT,
        "changed": True,
    }
    assert b'"on"' not in run.raw  # the value never leaves the guest


def test_restore_puts_back_a_value_that_was_present_before_any_test(
    run_recorded: RunRecorded, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FEATURE_FLAG", "base")
    run = run_with(run_recorded, tmp_path, [SETS, BASE], restore("FEATURE_FLAG", BASE))
    assert run.returncode == 0
    assert b'"base"' not in run.raw


def test_sham_restore_of_an_untouched_key_changes_nothing(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    run = run_with(run_recorded, tmp_path, [SETS, ABSENT], restore("OW_SHAM_PLACEBO", ABSENT))
    assert run.returncode == 1
    (event,) = run.of_type("intervention")
    assert event["changed"] is False


def test_transfer_applies_a_present_state_to_a_clean_victim(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    path = state_file(tmp_path, present=True, value="on")
    breaks = run_with(run_recorded, tmp_path, [ABSENT], transfer(ABSENT, path))
    assert breaks.returncode == 1
    assert breaks.of_type("intervention")[0]["changed"] is True
    assert run_with(run_recorded, tmp_path, [ON], transfer(ON, path)).returncode == 0


def test_transfer_of_an_absent_state_leaves_a_clean_victim_alone(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    path = state_file(tmp_path, present=False)
    run = run_with(run_recorded, tmp_path, [ABSENT], transfer(ABSENT, path))
    assert run.returncode == 0
    assert run.of_type("intervention")[0]["changed"] is False


def test_nothing_is_applied_when_the_boundary_node_does_not_run(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    run = run_with(run_recorded, tmp_path, [SETS, ON], restore("FEATURE_FLAG", ABSENT))
    assert run.returncode == 0
    assert run.of_type("intervention") == []


@pytest.mark.parametrize(
    "spec",
    [
        {"mode": "explode", "kind": "env", "name": "FEATURE_FLAG", "node": ABSENT},
        {"mode": "restore", "kind": "file", "name": "FEATURE_FLAG", "node": ABSENT},
        {"mode": "restore", "kind": "env", "name": "BAD-NAME", "node": ABSENT},
        {"mode": "transfer", "kind": "env", "name": "FEATURE_FLAG", "node": ABSENT},
        ["not", "an", "object"],
    ],
)
def test_an_invalid_spec_stops_the_run_before_any_test(
    run_recorded: RunRecorded, tmp_path: Path, spec: Any
) -> None:
    run = run_with(run_recorded, tmp_path, [SETS, ABSENT], spec)
    assert run.returncode == 4
    assert run.of_type("phase") == []


def capture(node: str, path: Path) -> dict[str, Any]:
    return {
        "mode": "capture",
        "kind": "env",
        "name": "FEATURE_FLAG",
        "node": node,
        "state_path": str(path),
    }


def test_capture_records_the_state_after_the_donor_teardown(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    captured = tmp_path / "captured.json"
    run = run_with(run_recorded, tmp_path, [SETS], capture(SETS, captured))
    assert run.returncode == 0
    assert json.loads(captured.read_text()) == {"present": True, "value": "on"}
    (event,) = run.of_type("intervention")
    assert (event["mode"], event["node"], event["changed"]) == ("capture", SETS, True)
    assert b'"on"' not in run.raw


def test_capture_reports_no_change_for_a_node_that_leaves_the_key_alone(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    captured = tmp_path / "captured.json"
    run = run_with(run_recorded, tmp_path, [ABSENT], capture(ABSENT, captured))
    assert json.loads(captured.read_text()) == {"present": False, "value": None}
    assert run.of_type("intervention")[0]["changed"] is False


def test_a_captured_state_transfers_into_a_clean_victim(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    captured = tmp_path / "captured.json"
    run_with(run_recorded, tmp_path, [SETS], capture(SETS, captured))
    receiver = run_with(run_recorded, tmp_path, [ABSENT], transfer(ABSENT, str(captured)))
    assert receiver.returncode == 1


def test_real_intervention_streams_parse_with_the_controller_schema(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    run = run_with(run_recorded, tmp_path, [SETS, ABSENT], restore("FEATURE_FLAG", ABSENT))
    events = parse_events(run.raw)
    (intervention,) = [e for e in events if isinstance(e, InterventionEvent)]
    assert intervention.node == ABSENT
