"""What a trace file says: each span's count and durations, refusals, repeats and reuse (ADR 0038).

This is the start of the blueprint's daily operating report. Percentiles are nearest-rank: the
p95 of 20 spans is the 19th shortest, so a small count is never interpolated past a measurement.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SpanStats:
    name: str
    count: int
    errors: int
    p50_ms: float
    p95_ms: float


@dataclass
class TraceSummary:
    traces: set[str] = field(default_factory=set)
    services: Counter[str] = field(default_factory=Counter)
    durations: dict[str, list[float]] = field(default_factory=dict)
    errors: Counter[str] = field(default_factory=Counter)
    error_types: Counter[str] = field(default_factory=Counter)
    transitions: Counter[tuple[str, str]] = field(default_factory=Counter)
    decisions: Counter[str] = field(default_factory=Counter)
    tools: Counter[str] = field(default_factory=Counter)
    replays: Counter[str] = field(default_factory=Counter)
    unreadable: int = 0

    @property
    def spans(self) -> int:
        return sum(len(d) for d in self.durations.values())

    def stats(self) -> list[SpanStats]:
        return [
            SpanStats(
                name,
                len(durations),
                self.errors[name],
                nearest_rank(durations, 50),
                nearest_rank(durations, 95),
            )
            for name, durations in sorted(self.durations.items())
        ]


def nearest_rank(values: Sequence[float], percentile: int) -> float:
    ordered = sorted(values)
    return ordered[max(1, math.ceil(percentile / 100 * len(ordered))) - 1]


def summarize_trace(lines: Iterable[str]) -> TraceSummary:
    summary = TraceSummary()
    for line in lines:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
            for resource in request["resourceSpans"]:
                service = _values(resource["resource"]["attributes"]).get("service.name", "?")
                for scope in resource["scopeSpans"]:
                    for span in scope["spans"]:
                        _count(summary, str(service), span)
        except (ValueError, KeyError, TypeError):
            summary.unreadable += 1
    return summary


def _count(summary: TraceSummary, service: str, span: dict[str, Any]) -> None:
    name = str(span["name"])
    started, ended = int(span["startTimeUnixNano"]), int(span["endTimeUnixNano"])
    summary.traces.add(str(span["traceId"]))
    summary.services[service] += 1
    summary.durations.setdefault(name, []).append((ended - started) / 1e6)
    described = _values(span.get("attributes", []))
    if span.get("status", {}).get("code") == 2:
        summary.errors[name] += 1
        summary.error_types[str(span["status"].get("message", "?"))] += 1
    for event in span.get("events", []):
        if event.get("name") == "ow.transition":
            moved = _values(event.get("attributes", []))
            summary.transitions[
                (str(moved.get("ow.phase_before")), str(moved["ow.phase_after"]))
            ] += 1
    if name == "ow.model_request":
        summary.decisions["from the record" if described.get("ow.reused") else "paid"] += 1
    elif name == "ow.validation" and "ow.code" in described:
        summary.decisions["refused"] += 1
    elif name == "ow.tool":
        summary.tools["calls"] += 1
        if "ow.repeat_of" in described:
            summary.tools["repeated"] += 1
        if described.get("ow.dispatched") is False:
            summary.tools["refused"] += 1
    elif name == "ow.replay":
        summary.replays["from the record" if described.get("ow.reused") else "paid"] += 1


def _values(attributes: list[dict[str, Any]]) -> dict[str, Any]:
    decoded: dict[str, Any] = {}
    for attribute in attributes:
        ((kind, value),) = attribute["value"].items()
        decoded[attribute["key"]] = int(value) if kind == "intValue" else value
    return decoded


def render(summary: TraceSummary, source: str) -> list[str]:
    services = ", ".join(f"{name} {count}" for name, count in sorted(summary.services.items()))
    traces = len(summary.traces)
    lines = [f"{source}: {traces} trace{'' if traces == 1 else 's'}, {summary.spans} spans"]
    if services:
        lines[0] += f" ({services})"
    if summary.unreadable:
        lines.append(f"unreadable lines: {summary.unreadable}, left out")
    if not summary.spans:
        return lines
    width = max(len(s.name) for s in summary.stats())
    lines.append(f"{'span':<{width}}  count  errors    p50 ms    p95 ms")
    for stats in summary.stats():
        lines.append(
            f"{stats.name:<{width}}  {stats.count:>5}  {stats.errors:>6}"
            f"  {stats.p50_ms:>8.1f}  {stats.p95_ms:>8.1f}"
        )
    if summary.error_types:
        kinds = ", ".join(f"{kind} {n}" for kind, n in sorted(summary.error_types.items()))
        lines.append(f"errors: {kinds}")
    if summary.transitions:
        moves = ", ".join(
            f"{before} -> {after} {n}" for (before, after), n in sorted(summary.transitions.items())
        )
        lines.append(f"transitions: {moves}")
    if summary.decisions:
        d = summary.decisions
        lines.append(
            f"decisions: {d['paid']} paid, {d['from the record']} from the record,"
            f" {d['refused']} refused"
        )
    if summary.tools:
        t = summary.tools
        lines.append(
            f"tool calls: {t['calls']}, {t['repeated']} repeated, {t['refused']} not dispatched"
        )
    if summary.replays:
        r = summary.replays
        lines.append(f"replays: {r['paid']} paid, {r['from the record']} from the record")
    return lines
