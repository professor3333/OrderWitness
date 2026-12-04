import json
from typing import Any

import pytest

from orderwitness.models import FailureSignature, Phase, ProbeResult
from orderwitness.probe.classify import InvalidReason, classify
from orderwitness.recorder.events import parse_events
from orderwitness.sandbox import RunReceipt

P, V = "t.py::test_polluter", "t.py::test_victim"
TARGET = FailureSignature(
    phase=Phase.CALL, exception_type="builtins.AssertionError", location="t.py:9"
)


def sig(location: str = "t.py:9", phase: str = "call") -> dict[str, Any]:
    return {
        "phase": phase,
        "exception_type": "builtins.AssertionError",
        "location": location,
        "message_fingerprint": "0" * 64,
    }


def clean(nodeid: str) -> list[dict[str, Any]]:
    return [phase(nodeid, when, "passed") for when in ("setup", "call", "teardown")]


def phase(
    nodeid: str, when: str, outcome: str, signature: dict[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "event": "phase",
        "nodeid": nodeid,
        "when": when,
        "outcome": outcome,
        "duration": 0.0,
        "signature": signature,
    }


def receipt(
    requested: tuple[str, ...],
    phases: list[dict[str, Any]],
    *,
    collection: dict[str, Any] | None = None,
    extra: list[dict[str, Any]] | None = None,
    finished: bool = True,
    timed_out: bool = False,
    stream_error: str | None = None,
) -> RunReceipt:
    start = {
        "event": "session_start",
        "recorder_version": 1,
        "python": "3.12.6",
        "pytest": "9.2.0",
        "hash_seed": "0",
        "plugins": [],
    }
    selected = list(requested)
    coll = collection or {
        "event": "collection",
        "collected": len(requested),
        "requested": selected,
        "selected": selected,
        "missing": [],
        "duplicates": [],
    }
    events = [start, *(extra or []), coll, *phases]
    if finished:
        events.append({"event": "session_finish", "exitstatus": 0})
    raw = "".join(json.dumps(dict(e, seq=i)) + "\n" for i, e in enumerate(events, start=1))
    return RunReceipt(
        requested=requested,
        events=parse_events(raw.encode()) if stream_error is None else (),
        exit_code=None if timed_out else 0,
        timed_out=timed_out,
        wall_ms=10,
        output_tail="",
        output_truncated=False,
        stream_error=stream_error,
    )


def victim_fails(location: str = "t.py:9", phase_name: str = "call") -> list[dict[str, Any]]:
    if phase_name == "setup":
        return [
            phase(V, "setup", "failed", sig(location, "setup")),
            phase(V, "teardown", "passed"),
        ]
    return [
        phase(V, "setup", "passed"),
        phase(V, "call", "failed", sig(location, phase_name)),
        phase(V, "teardown", "passed"),
    ]


def test_victim_alone_passing_is_a_pass() -> None:
    observation = classify(receipt((V,), clean(V)), V, TARGET)
    assert observation.result is ProbeResult.PASS
    assert observation.reason is None


def test_matching_failure_after_a_clean_polluter_is_a_target_fail() -> None:
    observation = classify(receipt((P, V), clean(P) + victim_fails()), V, TARGET)
    assert observation.result is ProbeResult.TARGET_FAIL
    assert observation.victim_signature is not None
    assert observation.victim_signature.matches(TARGET)


@pytest.mark.parametrize(
    ("location", "phase_name"), [("t.py:10", "call"), ("t.py:9", "setup"), ("other.py:9", "call")]
)
def test_a_different_failure_is_an_other_fail(location: str, phase_name: str) -> None:
    observation = classify(
        receipt((P, V), clean(P) + victim_fails(location, phase_name)), V, TARGET
    )
    assert observation.result is ProbeResult.OTHER_FAIL


def test_failure_without_a_project_frame_cannot_match() -> None:
    unlocated = [
        phase(V, "setup", "passed"),
        phase(V, "call", "failed", dict(sig(), location=None)),
    ]
    observation = classify(receipt((V,), [*unlocated, phase(V, "teardown", "passed")]), V, TARGET)
    assert observation.result is ProbeResult.OTHER_FAIL
    assert observation.victim_signature is None


def drifted_collection() -> dict[str, Any]:
    return {
        "event": "collection",
        "collected": 1,
        "requested": [P, V],
        "selected": [],
        "missing": [P],
        "duplicates": [],
    }


@pytest.mark.parametrize(
    ("build", "reason"),
    [
        (lambda: receipt((V,), clean(V), timed_out=True, finished=False), InvalidReason.TIMED_OUT),
        (lambda: receipt((V,), clean(V), stream_error="bad line"), InvalidReason.STREAM_ERROR),
        (lambda: receipt((V,), clean(V), finished=False), InvalidReason.INCOMPLETE),
        (
            lambda: receipt((V,), clean(V), extra=[{"event": "collect_error", "nodeid": "t.py"}]),
            InvalidReason.COLLECTION_ERROR,
        ),
        (lambda: receipt((P, V), [], collection=drifted_collection()), InvalidReason.DRIFT),
        (lambda: receipt((P, V), clean(V) + clean(P)), InvalidReason.ORDER_MISMATCH),
        (
            lambda: receipt(
                (P, V),
                [
                    phase(P, "setup", "passed"),
                    phase(P, "call", "failed", sig("t.py:3")),
                    phase(P, "teardown", "passed"),
                    *victim_fails(),
                ],
            ),
            InvalidReason.PREDECESSOR_NOT_CLEAN,
        ),
        (
            lambda: receipt(
                (P, V), [phase(P, "setup", "skipped"), phase(P, "teardown", "passed"), *clean(V)]
            ),
            InvalidReason.PREDECESSOR_NOT_CLEAN,
        ),
        (
            lambda: receipt((V,), [phase(V, "setup", "skipped"), phase(V, "teardown", "passed")]),
            InvalidReason.VICTIM_NOT_DECISIVE,
        ),
        (
            lambda: receipt(
                (V,),
                [
                    phase(V, "setup", "passed"),
                    phase(V, "call", "xfailed"),
                    phase(V, "teardown", "passed"),
                ],
            ),
            InvalidReason.VICTIM_NOT_DECISIVE,
        ),
    ],
)
def test_unusable_runs_are_invalid_with_a_reason(build: Any, reason: InvalidReason) -> None:
    observation = classify(build(), V, TARGET)
    assert observation.result is ProbeResult.INVALID
    assert observation.reason is reason


def test_victim_must_be_the_last_requested_node() -> None:
    with pytest.raises(ValueError, match="last node"):
        classify(receipt((V, P), clean(V) + clean(P)), V, TARGET)


def failing_predecessor_then_target() -> RunReceipt:
    return receipt(
        (P, V),
        [
            phase(P, "setup", "passed"),
            phase(P, "call", "failed", sig("t.py:3")),
            phase(P, "teardown", "passed"),
            *victim_fails(),
        ],
    )


def test_search_mode_judges_the_victim_even_when_a_predecessor_fails() -> None:
    observation = classify(
        failing_predecessor_then_target(), V, TARGET, require_clean_predecessors=False
    )
    assert observation.result is ProbeResult.TARGET_FAIL


def test_search_mode_still_rejects_order_mismatches_and_timeouts() -> None:
    mismatch = receipt((P, V), clean(V) + clean(P))
    assert classify(mismatch, V, TARGET, require_clean_predecessors=False).reason is (
        InvalidReason.ORDER_MISMATCH
    )
    timed_out = receipt((V,), clean(V), timed_out=True, finished=False)
    assert classify(timed_out, V, TARGET, require_clean_predecessors=False).reason is (
        InvalidReason.TIMED_OUT
    )


def test_strict_mode_is_the_default() -> None:
    assert classify(failing_predecessor_then_target(), V, TARGET).reason is (
        InvalidReason.PREDECESSOR_NOT_CLEAN
    )
