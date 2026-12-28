import json
from typing import Any

import pytest

from orderwitness.models import Outcome, Phase
from orderwitness.recorder.events import (
    CollectionEvent,
    EventStreamError,
    InterventionEvent,
    ObservationEvent,
    PhaseEvent,
    SessionFinish,
    SessionStart,
    parse_events,
)

SIGNATURE = {
    "phase": "call",
    "exception_type": "builtins.AssertionError",
    "location": "test_x.py:4",
    "message_fingerprint": "0" * 64,
}


def stream(*events: dict[str, Any]) -> bytes:
    lines = [dict(event, seq=index) for index, event in enumerate(events, start=1)]
    return "".join(json.dumps(line) + "\n" for line in lines).encode()


START = {
    "event": "session_start",
    "recorder_version": 1,
    "python": "3.8.10",
    "pytest": "6.2.5",
    "hash_seed": "0",
    "plugins": [["pytest-mock", "3.6.1"]],
}
COLLECTION = {
    "event": "collection",
    "collected": 3,
    "requested": ["test_x.py::test_a", "test_x.py::test_b"],
    "selected": ["test_x.py::test_a", "test_x.py::test_b"],
    "missing": [],
    "duplicates": [],
}
FAILED_CALL = {
    "event": "phase",
    "nodeid": "test_x.py::test_b",
    "when": "call",
    "outcome": "failed",
    "duration": 0.01,
    "signature": SIGNATURE,
}
FINISH = {"event": "session_finish", "exitstatus": 1}


def test_parses_a_complete_stream_into_typed_events() -> None:
    events = parse_events(stream(START, COLLECTION, FAILED_CALL, FINISH))
    start, collection, phase, finish = events
    assert isinstance(start, SessionStart)
    assert start.plugins == (("pytest-mock", "3.6.1"),)
    assert isinstance(collection, CollectionEvent)
    assert not collection.drifted
    assert isinstance(phase, PhaseEvent)
    assert phase.when is Phase.CALL
    assert phase.outcome is Outcome.FAILED
    assert isinstance(finish, SessionFinish)


def test_recorded_signature_converts_to_a_matchable_signature() -> None:
    (_, phase) = parse_events(stream(START, FAILED_CALL))
    assert isinstance(phase, PhaseEvent)
    assert phase.signature is not None
    signature = phase.signature.to_failure_signature()
    assert signature is not None
    assert signature.location == "test_x.py:4"


def test_signature_without_a_project_frame_is_not_matchable() -> None:
    event = dict(FAILED_CALL, signature=dict(SIGNATURE, location=None))
    (_, phase) = parse_events(stream(START, event))
    assert isinstance(phase, PhaseEvent)
    assert phase.signature is not None
    assert phase.signature.to_failure_signature() is None


def test_a_stream_cut_short_without_session_finish_is_accepted() -> None:
    assert len(parse_events(stream(START, COLLECTION))) == 2


def test_drift_is_exposed_on_the_collection_event() -> None:
    drifted = dict(COLLECTION, missing=["test_x.py::test_gone"], selected=[])
    (_, collection) = parse_events(stream(START, drifted))
    assert isinstance(collection, CollectionEvent)
    assert collection.drifted


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"", "empty"),
        (stream(COLLECTION, START), "begin with session_start"),
        (stream(START, START), "exactly one session_start"),
        (stream(START, FINISH, COLLECTION), "single last event"),
        (stream(START, dict(FAILED_CALL, outcome="exploded")), "not a valid recorder event"),
        (stream(START, dict(FAILED_CALL, extra="field")), "not a valid recorder event"),
        (stream(START, {"event": "unknown"}), "not a valid recorder event"),
        (b"\xff\xfe", "not UTF-8"),
    ],
)
def test_rejects_malformed_streams(raw: bytes, message: str) -> None:
    with pytest.raises(EventStreamError, match=message):
        parse_events(raw)


def test_rejects_non_contiguous_sequence_numbers() -> None:
    lines = [json.dumps(dict(START, seq=1)), json.dumps(dict(FINISH, seq=3))]
    with pytest.raises(EventStreamError, match="contiguous"):
        parse_events(("\n".join(lines) + "\n").encode())


def test_rejects_oversized_streams() -> None:
    with pytest.raises(EventStreamError, match="exceeds"):
        parse_events(stream(START, FINISH), max_bytes=10)


INTERVENTION = {
    "event": "intervention",
    "mode": "restore",
    "kind": "env",
    "name": "FEATURE_FLAG",
    "node": "test_x.py::test_b",
    "changed": True,
}


def test_parses_intervention_events() -> None:
    (_, event) = parse_events(stream(START, INTERVENTION))
    assert isinstance(event, InterventionEvent)
    assert (event.mode, event.name, event.changed) == ("restore", "FEATURE_FLAG", True)


@pytest.mark.parametrize(
    "override",
    [{"mode": "delete"}, {"kind": "file"}, {"changed": "yes"}, {"value": "secret"}],
)
def test_rejects_malformed_or_value_bearing_intervention_events(override: dict[str, Any]) -> None:
    with pytest.raises(EventStreamError, match="not a valid recorder event"):
        parse_events(stream(START, dict(INTERVENTION, **override)))


OBSERVATION = {
    "event": "observation",
    "node": "test_x.py::test_b",
    "changed": ["app.config:MODE", "app.registry:Registry.entries"],
    "report_truncated": False,
    "observed": 5,
    "snapshot_truncated": False,
    "skipped": 2,
    "withheld": 1,
    "unreachable": 0,
    "late_modules": 0,
    "snapshot_s": 0.004,
    "compare_s": 0.001,
    "retained_bytes": 1024,
}


def test_parses_observation_events_into_attribute_handles() -> None:
    (_, event) = parse_events(stream(START, OBSERVATION))
    assert isinstance(event, ObservationEvent)
    assert [str(handle) for handle in event.handles] == [
        "attr:app.config:MODE",
        "attr:app.registry:Registry.entries",
    ]


@pytest.mark.parametrize(
    "override",
    [
        pytest.param({"changed": ["b:x", "a:x"]}, id="unsorted"),
        pytest.param({"changed": ["a:x", "a:x"]}, id="duplicated"),
        pytest.param({"changed": ["app.config:API_TOKEN"]}, id="credential-like"),
        pytest.param({"changed": ["not a handle"]}, id="not-a-handle"),
        pytest.param({"changed": ["ow_recorder:OW_SHAM_PLACEBO"]}, id="the-recorder"),
        pytest.param({"changed": [f"m:v{i:02d}" for i in range(65)]}, id="over-the-cap"),
        pytest.param({"observed": -1}, id="negative-count"),
        pytest.param({"values": {"app.config:MODE": "strict"}}, id="value-bearing"),
        pytest.param({"digests": ["0" * 64]}, id="digest-bearing"),
    ],
)
def test_rejects_malformed_or_value_bearing_observation_events(override: dict[str, Any]) -> None:
    with pytest.raises(EventStreamError, match="not a valid recorder event"):
        parse_events(stream(START, dict(OBSERVATION, **override)))


def test_source_roots_are_optional_and_kept_out_of_receipts_when_empty() -> None:
    (plain,) = parse_events(stream(START))
    assert isinstance(plain, SessionStart)
    assert plain.source_roots == ()
    assert "source_roots" not in plain.model_dump(mode="json")
    (rooted,) = parse_events(stream(dict(START, source_roots=["src"])))
    assert isinstance(rooted, SessionStart)
    assert rooted.model_dump(mode="json")["source_roots"] == ["src"]
