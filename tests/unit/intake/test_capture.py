"""An incident from a recorded CI run: the first failure and every test before it (ADR 0033)."""

import json
from typing import Any

import pytest

from orderwitness.intake.capture import MAX_CAPTURED_BYTES, CaptureCode, capture_incident
from orderwitness.models import Phase
from orderwitness.models.incident import Provenance
from tests.unit.recorder.test_events import START, stream

REPOSITORY = "https://github.com/example/project"
REVISION = "ab" * 20
COLLECTION = {
    "event": "collection",
    "collected": 6,
    "requested": None,
    "selected": [],
    "missing": [],
    "duplicates": [],
}
FINISH = {"event": "session_finish", "exitstatus": 1}


def signature(node: str, when: str = "call", *, location: bool = True) -> dict[str, Any]:
    return {
        "phase": when,
        "exception_type": "builtins.AssertionError",
        "location": f"{node.split('::')[0]}:7" if location else None,
        "message_fingerprint": "f" * 64,
    }


def phase(node: str, when: str, outcome: str = "passed", **failure: Any) -> dict[str, Any]:
    failed = outcome == "failed"
    return {
        "event": "phase",
        "nodeid": node,
        "when": when,
        "outcome": outcome,
        "duration": 0.01,
        "signature": signature(node, when, **failure) if failed else None,
    }


def passes(node: str) -> list[dict[str, Any]]:
    return [phase(node, "setup"), phase(node, "call"), phase(node, "teardown")]


def fails(node: str, when: str = "call", **failure: Any) -> list[dict[str, Any]]:
    if when == "setup":
        return [phase(node, "setup", "failed", **failure), phase(node, "teardown")]
    return [phase(node, "setup"), phase(node, "call", "failed", **failure), phase(node, "teardown")]


def skips(node: str) -> list[dict[str, Any]]:
    return [phase(node, "setup", "skipped"), phase(node, "teardown")]


def run(*tests: list[dict[str, Any]], finish: bool = True, start: dict[str, Any] = START) -> bytes:
    phases = [event for test in tests for event in test]
    return stream(start, COLLECTION, *phases, *([FINISH] if finish else []))


def capture(raw: bytes) -> Any:
    return capture_incident(raw, repository=REPOSITORY, revision=REVISION)


A, B, V, W = (f"tests/test_m.py::test_{name}" for name in "abvw")


def test_the_first_failure_becomes_a_captured_incident_with_the_tests_before_it() -> None:
    got = capture(run(passes(A), passes(B), fails(V), passes(W), fails(W.replace("w", "x"))))
    assert got.code is CaptureCode.CAPTURED
    incident = got.incident
    assert incident is not None
    assert incident.order == (A, B, V)
    assert incident.victim == V
    assert incident.signature.phase is Phase.CALL
    assert incident.signature.location == "tests/test_m.py:7"
    assert incident.provenance is Provenance.CAPTURED
    assert (incident.repository, incident.revision, incident.image_digest) == (
        REPOSITORY,
        REVISION,
        None,
    )
    runner = incident.runner
    assert (runner.python_version, runner.pytest_version, runner.hash_seed) == (
        "3.8.10",
        "6.2.5",
        "0",
    )
    assert (got.tests_run, got.later_failures, got.retried) == (5, 1, None)
    assert got.reason == (
        f"{V} failed in call with builtins.AssertionError at tests/test_m.py:7, after 2 tests"
    )


def test_a_setup_failure_is_captured_with_its_phase() -> None:
    got = capture(run(passes(A), fails(V, "setup")))
    assert got.incident is not None
    assert got.incident.signature.phase is Phase.SETUP


def test_a_rerun_ends_the_order_and_leaves_the_victim_as_first_recorded() -> None:
    got = capture(run(passes(A), fails(V), passes(V), fails(B)))
    assert got.code is CaptureCode.CAPTURED
    assert got.incident is not None
    assert got.incident.order == (A, V)
    assert (got.tests_run, got.later_failures, got.retried) == (2, 0, V)


def test_a_skipped_test_before_the_victim_is_not_dropped_from_the_order() -> None:
    got = capture(run(passes(A), skips(B), fails(V)))
    assert got.code is CaptureCode.PREDECESSOR_NOT_CLEAN
    assert got.incident is None
    assert got.reason == (
        f"1 of the 2 tests before {V} did not pass every phase, first {B} (skipped in setup)"
    )


def test_parallel_workers_in_one_stream_have_no_worker_order() -> None:
    worker = run(passes(A), fails(V))
    got = capture(worker + worker)
    assert got.code is CaptureCode.MISSING_WORKER_ORDER
    assert got.reason.startswith("2 sessions wrote to one stream")
    lines = worker.splitlines(keepends=True)
    interleaved = b"".join(line for pair in zip(lines, lines, strict=True) for line in pair)
    assert capture(interleaved + b"{garbled\n").code is CaptureCode.MISSING_WORKER_ORDER


@pytest.mark.parametrize(
    ("raw", "code", "reason"),
    [
        (b"not json\n", CaptureCode.MALFORMED_STREAM, "line 1 is not a valid recorder event"),
        (
            b" " * (MAX_CAPTURED_BYTES + 1),
            CaptureCode.MALFORMED_STREAM,
            f"the stream is over {MAX_CAPTURED_BYTES} bytes",
        ),
        (
            run(passes(A), fails(V), finish=False),
            CaptureCode.INCOMPLETE,
            "the session did not finish; the run was cut short",
        ),
        (
            stream(START, {"event": "collect_error", "nodeid": "tests/test_m.py"}, FINISH),
            CaptureCode.COLLECTION_ERROR,
            "1 module failed to collect, first tests/test_m.py",
        ),
        (run(passes(A), passes(B)), CaptureCode.NO_FAILURE, "2 tests ran and none failed"),
        (run(fails(V), passes(A)), CaptureCode.FIRST_TEST, f"{V} failed and ran first"),
        (
            run(passes(A), fails(V, location=False)),
            CaptureCode.NO_SIGNATURE,
            f"{V} failed in call without a recordable signature",
        ),
        (
            run(passes(A), [phase(V, "call")], fails(B)),
            CaptureCode.MALFORMED_STREAM,
            f"a call phase of {V} has no setup",
        ),
        (
            run(passes(A), fails(V), start=dict(START, pytest="7.0.0.dev12+g1a2b")),
            CaptureCode.INVALID_INCIDENT,
            "pytest_version: must be a version such as 3.8 or 6.2.5",
        ),
    ],
)
def test_a_run_that_gives_no_incident_says_why(raw: bytes, code: CaptureCode, reason: str) -> None:
    got = capture(raw)
    assert (got.code, got.reason, got.incident) == (code, reason, None)


def test_tests_after_the_victim_never_enter_the_order() -> None:
    got = capture(run(passes(A), fails(V), passes(B), passes(W)))
    assert got.incident is not None
    assert got.incident.order == (A, V)
    assert json.loads(got.incident.model_dump_json())["provenance"] == "captured"


def test_the_incident_keeps_the_runs_source_roots() -> None:
    got = capture(run(passes(A), fails(V), start={**START, "source_roots": ["src"]}))
    assert got.incident is not None
    assert got.incident.runner.source_roots == ("src",)
    assert got.incident.runner.bare_command_line is True


def test_an_unusable_source_root_gives_no_incident() -> None:
    got = capture(run(passes(A), fails(V), start={**START, "source_roots": ["a:b"]}))
    assert got.code is CaptureCode.INVALID_INCIDENT
    assert "source_roots" in got.reason


def test_the_incident_keeps_the_projects_own_installed_packages() -> None:
    got = capture(run(passes(A), fails(V), start={**START, "distributions": ["greeter==1.0"]}))
    assert got.incident is not None
    assert got.incident.runner.distributions == ("greeter==1.0",)
