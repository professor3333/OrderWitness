"""The files a guest writes are made empty by the runner, so empty means the guest wrote nothing."""

import json
from pathlib import Path

from orderwitness.sandbox import HandleState
from orderwitness.sandbox.command import MAX_EVENT_BYTES, read_events
from tests.unit.probe.test_classify import clean, receipt


def test_a_missing_or_empty_event_file_is_no_event_stream(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    assert read_events(path) == ((), "recorder produced no event stream")
    path.touch()
    assert read_events(path) == ((), "recorder produced no event stream")


def test_an_event_stream_too_large_to_be_a_recorders_is_not_read(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    with path.open("wb") as handle:
        handle.truncate(MAX_EVENT_BYTES + 1)
    assert read_events(path) == ((), "the event stream is larger than 64 MiB")


def test_a_recorders_event_stream_in_the_file_the_runner_made_is_read(tmp_path: Path) -> None:
    made = receipt(("t.py::test_a",), clean("t.py::test_a"))
    path = tmp_path / "events.jsonl"
    path.touch()
    with path.open("a", encoding="utf-8") as handle:
        for seq, event in enumerate(made.events, start=1):
            handle.write(json.dumps(dict(event.model_dump(mode="json"), seq=seq)) + "\n")
    assert read_events(path) == (made.events, None)


def test_a_missing_or_empty_state_file_is_no_captured_state(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    assert HandleState.read(path) is None
    path.touch()
    assert HandleState.read(path) is None
    HandleState(present=True, value="x").write(path)
    assert HandleState.read(path) == HandleState(present=True, value="x")
