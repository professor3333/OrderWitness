from orderwitness.recorder.events import PhaseEvent, SessionFinish, SessionStart, parse_events
from tests.conftest import GuestInterpreter
from tests.integration.recorder.conftest import RunRecorded

MIXED = {
    "test_mixed.py": """
        import pytest

        def test_passes():
            assert True

        def test_fails():
            assert 1 == 2

        @pytest.mark.skip(reason="not today")
        def test_skipped():
            pass

        @pytest.mark.xfail(reason="known")
        def test_xfails():
            assert False

        @pytest.mark.xfail(reason="fixed already")
        def test_xpasses():
            assert True
    """
}


def test_session_start_describes_the_interpreter(
    run_recorded: RunRecorded, guest: GuestInterpreter
) -> None:
    run = run_recorded(MIXED)
    start = run.events[0]
    assert start["event"] == "session_start"
    assert start["seq"] == 1
    assert start["recorder_version"] == 1
    assert start["python"] == guest.python_version
    assert start["pytest"] == guest.pytest_version
    assert isinstance(start["plugins"], list)


def test_every_phase_is_reported_in_execution_order(run_recorded: RunRecorded) -> None:
    run = run_recorded(MIXED)
    phases = [(e["nodeid"], e["when"], e["outcome"]) for e in run.of_type("phase")]
    short = [(nodeid.removeprefix("test_mixed.py::"), when, out) for nodeid, when, out in phases]
    assert short == [
        ("test_passes", "setup", "passed"),
        ("test_passes", "call", "passed"),
        ("test_passes", "teardown", "passed"),
        ("test_fails", "setup", "passed"),
        ("test_fails", "call", "failed"),
        ("test_fails", "teardown", "passed"),
        ("test_skipped", "setup", "skipped"),
        ("test_skipped", "teardown", "passed"),
        ("test_xfails", "setup", "passed"),
        ("test_xfails", "call", "xfailed"),
        ("test_xfails", "teardown", "passed"),
        ("test_xpasses", "setup", "passed"),
        ("test_xpasses", "call", "xpassed"),
        ("test_xpasses", "teardown", "passed"),
    ]
    assert all(nodeid.startswith("test_mixed.py::") for nodeid, _, _ in phases)


def test_sequence_numbers_are_contiguous(run_recorded: RunRecorded) -> None:
    run = run_recorded(MIXED)
    assert [e["seq"] for e in run.events] == list(range(1, len(run.events) + 1))


def test_session_finish_records_the_exit_status(run_recorded: RunRecorded) -> None:
    run = run_recorded(MIXED)
    assert run.returncode == 1
    assert run.events[-1] == {"event": "session_finish", "exitstatus": 1, "seq": len(run.events)}


def test_plugin_is_inert_without_an_events_path(run_recorded: RunRecorded) -> None:
    run = run_recorded({"test_ok.py": "def test_ok():\n    assert True\n"}, record=False)
    assert run.returncode == 0
    assert run.events == []


def test_real_stream_parses_with_the_strict_controller_schema(run_recorded: RunRecorded) -> None:
    events = parse_events(run_recorded(MIXED).raw)
    assert isinstance(events[0], SessionStart)
    assert isinstance(events[-1], SessionFinish)
    assert sum(isinstance(e, PhaseEvent) for e in events) == 14
