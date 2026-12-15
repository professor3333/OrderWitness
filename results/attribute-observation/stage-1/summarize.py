"""Summarize the stage 1 measurement: one row per incident, then the stop rule's two checks.

python3 summarize.py runs.jsonl
"""

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

LIMIT_S = 15.0
"""The fast profile's replay limit."""


def counted(runs: list[dict[str, Any]]) -> str:
    """The outcomes of some replays, as ``outcome n/N`` for each outcome seen."""
    outcomes = sorted({run["result"] for run in runs})
    return ", ".join(
        f"{outcome} {sum(run['result'] == outcome for run in runs)}/{len(runs)}"
        for outcome in outcomes
    )


def row(incident: str, runs: list[dict[str, Any]]) -> tuple[str, bool]:
    """The table row of one incident, and whether its outcome differed between the arms."""
    plain = [run for run in runs if run["arm"] == "plain"]
    observed = [run for run in runs if run["arm"] == "observed"]
    differs = {r["result"] for r in plain} != {r["result"] for r in observed} or (
        len({r["result"] for r in runs}) != 1
    )
    events = [run["observation"] for run in observed if run["observation"] is not None]
    if not events:
        cells = ["-"] * 7
    else:
        first = events[0]
        stable = len({tuple(event["changed"]) for event in events}) == 1
        cells = [
            f"{len(first['changed'])}{'' if stable else ' (varies)'}",
            str(first["observed"]) + (" (cut)" if first["snapshot_truncated"] else ""),
            str(first["skipped"]),
            str(first["withheld"]),
            str(first["unreachable"]),
            str(first["late_modules"]),
            f"{statistics.median(e['snapshot_s'] + e['compare_s'] for e in events):.3f}",
        ]
    walls = (
        f"{statistics.median(r['wall_ms'] for r in plain):.0f} / "
        f"{statistics.median(r['wall_ms'] for r in observed):.0f}"
    )
    cells = [f"`{incident}`", counted(plain), counted(observed), *cells, walls]
    return "| " + " | ".join(cells) + " |", differs


def main(path: Path) -> None:
    runs = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    by_incident: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in runs:
        by_incident[run["incident"]].append(run)
    print(
        "| Incident | Plain | Observed | Named | Recorded | Skipped | Withheld | Unreachable"
        " | Late modules | Observing, s (median) | Wall ms, plain / observed (median) |"
    )
    print("|:--|:--|:--|--:|--:|--:|--:|--:|--:|--:|--:|")
    differing = []
    for incident in sorted(by_incident):
        line, differs = row(incident, by_incident[incident])
        print(line)
        if differs:
            differing.append(incident)
    events = [run["observation"] for run in runs if run["observation"] is not None]
    slowest = max(event["snapshot_s"] + event["compare_s"] for event in events)
    print()
    print("replays:", len(runs), "observed replays with an event:", len(events))
    print("incidents whose outcome differs between the arms:", differing or "none")
    print("timed-out replays:", sum(run["timed_out"] for run in runs))
    print(f"slowest observing (snapshot + compare): {slowest:.3f} s of the {LIMIT_S:.0f} s limit")
    print("largest retained snapshot:", max(event["retained_bytes"] for event in events), "bytes")
    print()
    for incident in sorted(by_incident):
        named = next((e for e in (r["observation"] for r in by_incident[incident]) if e), None)
        if named is not None and named["changed"]:
            print(f"{incident}: {', '.join(named['changed'])}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
