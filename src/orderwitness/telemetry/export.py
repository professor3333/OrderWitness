"""Spans as OTLP/JSON lines in a local file, holding only allowlisted attributes (ADR 0038).

Each line is one OTLP export request, the format of the OpenTelemetry Collector's file
exporter, so its ``otlpjsonfile`` receiver can read the file. Nothing is sent anywhere else.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, SpanLimits, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import SpanContext, StatusCode

from orderwitness import __version__
from orderwitness.telemetry.spans import install, uninstall

CONTROLLER = "orderwitness-controller"
VERIFIER = "orderwitness-verifier"
SCOPE = "orderwitness"
MAX_STRING = 128
"""The longest string an attribute keeps; digests and keys fit, and nothing else should be long."""

RESOURCE_ATTRIBUTES = frozenset({"service.name", "service.version"})
SPAN_ATTRIBUTES = frozenset(
    {
        "ow.action",
        "ow.actor",
        "ow.arm",
        "ow.attempt_key",
        "ow.candidate_digest",
        "ow.claim_level",
        "ow.code",
        "ow.dispatched",
        "ow.dropped_attributes",
        "ow.end",
        "ow.error",
        "ow.image",
        "ow.input_tokens",
        "ow.job_key",
        "ow.messages",
        "ow.model_id",
        "ow.observes",
        "ow.outcome",
        "ow.output_tokens",
        "ow.phase_after",
        "ow.phase_before",
        "ow.policy_hash",
        "ow.policy_version",
        "ow.prompt_bytes",
        "ow.reads_code",
        "ow.repeat_of",
        "ow.replay",
        "ow.restores",
        "ow.resumed",
        "ow.reused",
        "ow.role",
        "ow.run_id",
        "ow.seed",
        "ow.stale_reasons",
        "ow.step",
        "ow.steps",
        "ow.stop",
        "ow.strategy",
        "ow.system_prompt_sha256",
        "ow.task_hash",
        "ow.task_prompt_sha256",
        "ow.tests",
        "ow.tree_sha256",
        "ow.trial",
        "ow.trials",
        "ow.verdict",
        "ow.verifier_key_id",
        "ow.wall_ms",
    }
)
"""Every attribute a span may carry: identifiers, digests, codes, counts and timings."""

_CLASS_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
_INTERNAL = 1
_STATUS = {StatusCode.UNSET: 0, StatusCode.OK: 1, StatusCode.ERROR: 2}


class TraceFileError(Exception):
    """The trace file cannot be opened for appending."""


class OtlpJsonLines(SpanExporter):
    """Appends each export as one OTLP/JSON line; creates the file readable by its owner only."""

    def __init__(self, path: Path) -> None:
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_CLOEXEC
        self._fd: int | None = os.open(path, flags, 0o600)

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        if self._fd is None or not spans:
            return SpanExportResult.FAILURE if self._fd is None else SpanExportResult.SUCCESS
        line = json.dumps(export_request(spans), separators=(",", ":")) + "\n"
        data = memoryview(line.encode("utf-8"))
        while data:
            data = data[os.write(self._fd, data) :]
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


@contextmanager
def tracing(path: Path, service: str) -> Iterator[None]:
    """Trace the block's spans into ``path``, with a provider of its own, never the global one."""
    try:
        exporter = OtlpJsonLines(path)
    except OSError as error:
        raise TraceFileError(
            f"the trace file {path} cannot be written: {error.strerror}"
        ) from error
    provider = TracerProvider(
        sampler=ALWAYS_ON,
        resource=Resource({"service.name": service, "service.version": __version__}),
        shutdown_on_exit=False,
        span_limits=SpanLimits(
            max_attributes=64,
            max_events=64,
            max_links=0,
            max_span_attributes=64,
            max_event_attributes=16,
            max_link_attributes=0,
            max_attribute_length=MAX_STRING,
            max_span_attribute_length=MAX_STRING,
        ),
    )
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    token = install(provider.get_tracer(SCOPE, __version__))
    try:
        yield
    finally:
        uninstall(token)
        provider.shutdown()


def export_request(spans: Sequence[ReadableSpan]) -> dict[str, Any]:
    """One OTLP export request: spans grouped by resource, then by instrumentation scope."""
    groups: dict[str, dict[str, Any]] = {}
    for span in spans:
        context = span.get_span_context()
        if context is None:
            continue
        resource = _attributes(span.resource.attributes, RESOURCE_ATTRIBUTES)[0]
        scope = span.instrumentation_scope
        scope_json = {
            "name": scope.name if scope else "",
            "version": scope.version if scope else "",
        }
        group = groups.setdefault(
            json.dumps([resource, scope_json], sort_keys=True),
            {"resource": {"attributes": resource}, "scope": scope_json, "spans": []},
        )
        group["spans"].append(_span(span, context))
    return {
        "resourceSpans": [
            {
                "resource": group["resource"],
                "scopeSpans": [{"scope": group["scope"], "spans": group["spans"]}],
            }
            for group in groups.values()
        ]
    }


def _span(span: ReadableSpan, context: SpanContext) -> dict[str, Any]:
    attributes, dropped = _attributes(span.attributes or {}, SPAN_ATTRIBUTES)
    if dropped:
        attributes.append(_attribute("ow.dropped_attributes", dropped))
    written: dict[str, Any] = {
        "traceId": f"{context.trace_id:032x}",
        "spanId": f"{context.span_id:016x}",
        "name": span.name,
        "kind": _INTERNAL,
        "startTimeUnixNano": str(span.start_time or 0),
        "endTimeUnixNano": str(span.end_time or 0),
        "attributes": attributes,
    }
    if span.parent is not None:
        written["parentSpanId"] = f"{span.parent.span_id:016x}"
    if span.events:
        written["events"] = [
            {
                "timeUnixNano": str(event.timestamp),
                "name": event.name,
                "attributes": _attributes(event.attributes or {}, SPAN_ATTRIBUTES)[0],
            }
            for event in span.events
        ]
    status: dict[str, Any] = {}
    if span.status.status_code is not StatusCode.UNSET:
        status["code"] = _STATUS[span.status.status_code]
        described = span.status.description
        if described and _CLASS_NAME.fullmatch(described):
            status["message"] = described
    written["status"] = status
    return written


def _attributes(given: Mapping[str, Any], allowed: frozenset[str]) -> tuple[list[Any], int]:
    kept, dropped = [], 0
    for key, value in given.items():
        if key in allowed and isinstance(value, str | bool | int | float):
            kept.append(_attribute(key, value))
        else:
            dropped += 1
    return kept, dropped


def _attribute(key: str, value: str | bool | int | float) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"key": key, "value": {"boolValue": value}}
    if isinstance(value, int):
        return {"key": key, "value": {"intValue": str(value)}}
    if isinstance(value, float):
        return {"key": key, "value": {"doubleValue": value}}
    return {"key": key, "value": {"stringValue": value[:MAX_STRING]}}
