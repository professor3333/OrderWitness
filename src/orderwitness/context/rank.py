"""Rank the tests before a victim by how directly they write shared state.

Scores follow the blueprint's order: direct state-key matches first, then
weaker signals. They are hints for choosing the next replay, never evidence.

===== ===================================================================
score signal
===== ===================================================================
4     writes an environment variable whose name the victim's source names
3     writes an environment variable named by a literal
2     changes the environment through a computed key or a bulk operation
1     assigns an attribute of something imported, or a module global
0     no shared-state write found, or the test could not be read
===== ===================================================================
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from pydantic import Field

from orderwitness.context.writes import SourceReader, StateWrite, WriteKind
from orderwitness.models.base import StrictModel
from orderwitness.models.incident import NodeId

MAX_SCORE = 4
TIER_LABELS = {
    4: "tests that write an environment variable the victim names",
    3: "tests that write a literal environment variable",
    2: "tests that change the environment",
    1: "tests that write any shared state found",
}


class RankedTest(StrictModel):
    nodeid: NodeId
    score: int = Field(ge=0, le=MAX_SCORE)
    reasons: tuple[str, ...]
    writes: tuple[StateWrite, ...] = ()


def rank_predecessors(project: Path, order: Sequence[str]) -> tuple[RankedTest, ...]:
    """Score every predecessor of the victim, the last node of ``order``, in captured order."""
    if len(order) < 2:
        raise ValueError("the order needs at least one predecessor and the victim")
    reader = SourceReader(project)
    named = victim_names(project, order[-1])
    ranked = []
    for nodeid in order[:-1]:
        source = reader.read(nodeid)
        if not source.found:
            ranked.append(RankedTest(nodeid=nodeid, score=0, reasons=(f"not read: {source.note}",)))
            continue
        scored = sorted(
            {(_score(w, named), _reason(w, named)) for w in source.writes},
            key=lambda pair: (-pair[0], pair[1]),
        )
        ranked.append(
            RankedTest(
                nodeid=nodeid,
                score=scored[0][0] if scored else 0,
                reasons=tuple(reason for _, reason in scored) or ("no shared-state write found",),
                writes=source.writes,
            )
        )
    return tuple(ranked)


def victim_names(project: Path, victim: str) -> frozenset[str]:
    """The string literals the victim's code names: its body, setup and helpers."""
    return SourceReader(project).read(victim).strings


def _score(write: StateWrite, named: frozenset[str]) -> int:
    if write.kind is WriteKind.ENV_KEY:
        return 4 if write.target in named else 3
    if write.kind is WriteKind.ENV_COMPUTED:
        return 2
    return 1


def _reason(write: StateWrite, named: frozenset[str]) -> str:
    where = f"line {write.line}" + (f", in {write.via}()" if write.via else "")
    if write.kind is WriteKind.ENV_KEY:
        also = ", which the victim names" if write.target in named else ""
        return f"writes environment variable {write.target}{also} ({where})"
    if write.kind is WriteKind.ENV_COMPUTED:
        return f"changes the environment through a computed key ({where})"
    if write.kind is WriteKind.MODULE_GLOBAL:
        return f"writes module global {write.target} ({where})"
    return f"assigns {write.target} ({where})"
