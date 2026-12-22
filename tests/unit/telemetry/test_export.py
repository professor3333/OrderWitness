"""Spans written as OTLP/JSON lines, with only allowlisted attributes and no exception text."""

import json
import stat
from pathlib import Path
from typing import Any

import pytest
from opentelemetry import trace

from orderwitness import __version__
from orderwitness.telemetry.export import CONTROLLER, MAX_STRING, VERIFIER, tracing
from orderwitness.telemetry.spans import event, span
from orderwitness.telemetry.spans import tracing as is_tracing


def read(path: Path) -> list[dict[str, Any]]:
    """Every span in the file, each with its resource's service name, in the order written."""
    spans: list[dict[str, Any]] = []
    for line in path.read_text().splitlines():
        for resource in json.loads(line)["resourceSpans"]:
            service = values(resource["resource"]["attributes"])["service.name"]
            for scope in resource["scopeSpans"]:
                assert scope["scope"] == {"name": "orderwitness", "version": __version__}
                spans.extend(s | {"service": service} for s in scope["spans"])
    return spans


def values(attributes: list[dict[str, Any]]) -> dict[str, Any]:
    decoded: dict[str, Any] = {}
    for attribute in attributes:
        ((kind, value),) = attribute["value"].items()
        decoded[attribute["key"]] = int(value) if kind == "intValue" else value
    return decoded


class GuestFailedError(RuntimeError):
    pass


def test_spans_nest_and_are_written_as_otlp_json_lines(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER):
        assert is_tracing()
        with span("ow.job", {"ow.run_id": "r1", "ow.resumed": False}) as root:
            with span("ow.tool", {"ow.step": 3, "ow.dispatched": True}):
                event("ow.transition", {"ow.phase_before": "queued", "ow.phase_after": "preparing"})
            root.set_attribute("ow.end", "submitted")
    assert not is_tracing()

    tool, job = read(path)
    assert len(path.read_text().splitlines()) == 2
    assert (job["name"], tool["name"]) == ("ow.job", "ow.tool")
    assert job["service"] == CONTROLLER
    assert len(job["traceId"]) == 32
    assert len(job["spanId"]) == 16
    assert tool["traceId"] == job["traceId"]
    assert tool["parentSpanId"] == job["spanId"]
    assert "parentSpanId" not in job
    assert job["kind"] == tool["kind"] == 1
    assert int(job["startTimeUnixNano"]) <= int(tool["startTimeUnixNano"])
    assert int(tool["endTimeUnixNano"]) <= int(job["endTimeUnixNano"])
    assert values(job["attributes"]) == {
        "ow.run_id": "r1",
        "ow.resumed": False,
        "ow.end": "submitted",
    }
    assert values(tool["attributes"]) == {"ow.step": 3, "ow.dispatched": True}
    assert tool["attributes"][0]["value"] == {"intValue": "3"}
    (transition,) = tool["events"]
    assert transition["name"] == "ow.transition"
    assert values(transition["attributes"]) == {
        "ow.phase_before": "queued",
        "ow.phase_after": "preparing",
    }
    assert job["status"] == {}


def test_only_allowlisted_attributes_are_written_and_strings_are_cut(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER), span("ow.job", {"ow.run_id": "r" * 500}) as root:
        root.set_attribute("ow.node_id", "tests/test_secret.py::test_x")
        root.set_attribute("ow.restores", (1, 2))
        root.set_attribute("ow.wall_ms", 812.5)
    (written,) = read(path)
    assert values(written["attributes"]) == {
        "ow.run_id": "r" * MAX_STRING,
        "ow.wall_ms": 812.5,
        "ow.dropped_attributes": 2,
    }
    assert "test_secret" not in path.read_text()


def test_an_exception_is_recorded_by_its_type_alone(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    with tracing(path, VERIFIER), pytest.raises(GuestFailedError), span("ow.trial"):
        raise GuestFailedError("guest stderr: /Users/someone/private/path")
    (written,) = read(path)
    assert written["status"] == {"code": 2, "message": "GuestFailedError"}
    assert values(written["attributes"]) == {"ow.error": "GuestFailedError"}
    assert "events" not in written
    assert "private" not in path.read_text()


def test_nothing_is_written_or_needed_when_not_tracing(tmp_path: Path) -> None:
    with span("ow.job", {"ow.run_id": "r1"}) as root:
        root.set_attribute("ow.end", "closed")
        event("ow.transition", {"ow.phase_after": "closed"})
    assert not is_tracing()
    assert list(tmp_path.iterdir()) == []


def test_each_command_traces_on_its_own_and_the_global_provider_is_untouched(
    tmp_path: Path,
) -> None:
    before = trace.get_tracer_provider()
    path = tmp_path / "trace.jsonl"
    for service in (CONTROLLER, VERIFIER):
        with tracing(path, service), span("ow.job"):
            pass
    first, second = read(path)
    assert (first["service"], second["service"]) == (CONTROLLER, VERIFIER)
    assert first["traceId"] != second["traceId"]
    assert trace.get_tracer_provider() is before


def test_the_environment_adds_nothing_to_the_resource(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OTEL_RESOURCE_ATTRIBUTES", "host.name=someone-laptop,user=someone")
    monkeypatch.setenv("OTEL_SERVICE_NAME", "elsewhere")
    path = tmp_path / "trace.jsonl"
    with tracing(path, CONTROLLER), span("ow.job"):
        pass
    (line,) = path.read_text().splitlines()
    (resource,) = json.loads(line)["resourceSpans"]
    assert values(resource["resource"]["attributes"]) == {
        "service.name": CONTROLLER,
        "service.version": __version__,
    }


def test_the_file_is_private_and_appended_to(tmp_path: Path) -> None:
    path = tmp_path / "trace.jsonl"
    for _ in range(2):
        with tracing(path, CONTROLLER), span("ow.job"):
            pass
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert len(read(path)) == 2
