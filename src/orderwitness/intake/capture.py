"""An incident from a project's own recorded CI run (ADR 0033).

The recorder's event stream says what ran, in which order, and how the first
failure failed. The repository and revision are given by the caller, never
read from the stream: on intake they come from the signed delivery.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum

from pydantic import ValidationError

from orderwitness.models.enums import Outcome, Phase
from orderwitness.models.incident import IncidentManifest, Provenance, RunnerConfig
from orderwitness.recorder.events import (
    CollectError,
    EventStreamError,
    PhaseEvent,
    RecorderEvent,
    SessionFinish,
    SessionStart,
    parse_events,
)

MAX_CAPTURED_BYTES = 32 * 1024 * 1024
"""A whole CI suite's stream: three phase events per test, so larger than a replay's."""


class CaptureCode(StrEnum):
    CAPTURED = "captured"
    MISSING_WORKER_ORDER = "missing_worker_order"
    MALFORMED_STREAM = "malformed_stream"
    INCOMPLETE = "incomplete"
    COLLECTION_ERROR = "collection_error"
    NO_FAILURE = "no_failure"
    FIRST_TEST = "first_test"
    NO_SIGNATURE = "no_signature"
    PREDECESSOR_NOT_CLEAN = "predecessor_not_clean"
    INVALID_INCIDENT = "invalid_incident"


@dataclass(frozen=True)
class Execution:
    """One test's phases, from its setup to the next test's setup."""

    nodeid: str
    phases: tuple[PhaseEvent, ...]

    @property
    def clean(self) -> bool:
        """Passed all three phases, as a replay requires of every predecessor."""
        return len(self.phases) == 3 and all(p.outcome is Outcome.PASSED for p in self.phases)

    @property
    def failure(self) -> PhaseEvent | None:
        return next((p for p in self.phases if p.outcome is Outcome.FAILED), None)


@dataclass(frozen=True)
class Capture:
    """What one recorded run gave: an incident, or the reason there is none."""

    code: CaptureCode
    reason: str
    incident: IncidentManifest | None = None
    tests_run: int = 0
    later_failures: int = 0
    """Failing tests after the victim, which ran after a failure and are left out."""
    retried: str | None = None
    """The first test that ran a second time; the captured order ends before it."""


def capture_incident(raw: bytes, *, repository: str, revision: str) -> Capture:
    """The run's first failing test as an incident, with every test that ran before it."""
    if len(raw) > MAX_CAPTURED_BYTES:
        return Capture(
            CaptureCode.MALFORMED_STREAM, f"the stream is over {MAX_CAPTURED_BYTES} bytes"
        )
    starts = _session_starts(raw)
    if starts > 1:
        return Capture(
            CaptureCode.MISSING_WORKER_ORDER,
            f"{starts} sessions wrote to one stream, as parallel workers do; "
            "run the recorded job serially",
        )
    try:
        events = parse_events(raw, max_bytes=MAX_CAPTURED_BYTES)
    except EventStreamError as error:
        return Capture(CaptureCode.MALFORMED_STREAM, str(error))
    if not isinstance(events[-1], SessionFinish):
        return Capture(CaptureCode.INCOMPLETE, "the session did not finish; the run was cut short")
    errors = [event.nodeid for event in events if isinstance(event, CollectError)]
    if errors:
        return Capture(
            CaptureCode.COLLECTION_ERROR,
            f"{len(errors)} {_tests(len(errors), 'module')} failed to collect, first {errors[0]}",
        )
    try:
        executions, retried = _executions(events)
    except EventStreamError as error:
        return Capture(CaptureCode.MALFORMED_STREAM, str(error))
    ran = len(executions)
    first = next((i for i, run in enumerate(executions) if run.failure is not None), None)
    if first is None:
        return Capture(
            CaptureCode.NO_FAILURE,
            f"{ran} {_tests(ran)} ran and none failed",
            tests_run=ran,
            retried=retried,
        )
    victim = executions[first]
    later = sum(run.failure is not None for run in executions[first + 1 :])

    def refused(code: CaptureCode, reason: str) -> Capture:
        return Capture(code, reason, tests_run=ran, later_failures=later, retried=retried)

    if first == 0:
        return refused(CaptureCode.FIRST_TEST, f"{victim.nodeid} failed and ran first")
    failed = victim.failure
    assert failed is not None  # noqa: S101 - chosen above for having one
    signature = failed.signature.to_failure_signature() if failed.signature else None
    if signature is None:
        return refused(
            CaptureCode.NO_SIGNATURE,
            f"{victim.nodeid} failed in {failed.when.value} without a recordable signature",
        )
    unclean = [run for run in executions[:first] if not run.clean]
    if unclean:
        return refused(
            CaptureCode.PREDECESSOR_NOT_CLEAN,
            f"{len(unclean)} of the {first} {_tests(first)} before {victim.nodeid} did not pass "
            f"every phase, first {unclean[0].nodeid} ({_outcome(unclean[0])})",
        )
    start = events[0]
    assert isinstance(start, SessionStart)  # noqa: S101 - parse_events requires it
    try:
        incident = IncidentManifest(
            schema_version=1,
            repository=repository,
            revision=revision,
            runner=RunnerConfig(
                python_version=start.python,
                pytest_version=start.pytest,
                hash_seed=start.hash_seed,
                source_roots=start.source_roots,
                distributions=start.distributions,
                bare_command_line=True,
            ),
            order=tuple(run.nodeid for run in executions[: first + 1]),
            victim=victim.nodeid,
            signature=signature,
            provenance=Provenance.CAPTURED,
        )
    except ValidationError as error:
        problem = error.errors()[0]
        where = ".".join(str(part) for part in problem["loc"])
        said = str(problem["msg"]).removeprefix("Value error, ")
        return refused(CaptureCode.INVALID_INCIDENT, f"{where}: {said}")
    return Capture(
        CaptureCode.CAPTURED,
        f"{victim.nodeid} failed in {signature.phase.value} with {signature.exception_type} "
        f"at {signature.location}, after {first} {_tests(first)}",
        incident,
        tests_run=ran,
        later_failures=later,
        retried=retried,
    )


def _session_starts(raw: bytes) -> int:
    """Count sessions without trusting the stream to parse: parallel writes interleave lines."""
    count = 0
    for line in raw.splitlines():
        if b"session_start" not in line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        count += isinstance(record, dict) and record.get("event") == "session_start"
    return count


def _executions(events: tuple[RecorderEvent, ...]) -> tuple[list[Execution], str | None]:
    """Each test's phases in the order its setup ran, ending before the first test run again."""
    runs: list[Execution] = []
    seen: set[str] = set()
    current: list[PhaseEvent] = []
    for event in events:
        if not isinstance(event, PhaseEvent):
            continue
        if event.when is Phase.SETUP:
            if current:
                runs.append(Execution(current[0].nodeid, tuple(current)))
            if event.nodeid in seen:
                return runs, event.nodeid
            seen.add(event.nodeid)
            current = [event]
        elif current and event.nodeid == current[0].nodeid:
            current.append(event)
        else:
            raise EventStreamError(f"a {event.when.value} phase of {event.nodeid} has no setup")
    if current:
        runs.append(Execution(current[0].nodeid, tuple(current)))
    return runs, None


def _outcome(run: Execution) -> str:
    unusual = next((p for p in run.phases if p.outcome is not Outcome.PASSED), None)
    if unusual is None:
        return f"{len(run.phases)} of 3 phases recorded"
    return f"{unusual.outcome.value} in {unusual.when.value}"


def _tests(count: int, noun: str = "test") -> str:
    return noun if count == 1 else f"{noun}s"
