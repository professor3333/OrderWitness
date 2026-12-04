"""Search a captured order for the test that breaks the victim.

The search spends single exploratory replays, one fresh process each:

1. The captured order must fail with the target; otherwise the incident is
   not reproducible here and the search stops.
2. The victim must pass alone; otherwise the failure is not order-dependent.
3. The predecessors are narrowed with order-preserving delta debugging until
   the remaining prefix is 1-minimal, within one total budget.

A single remaining test is a polluter candidate; several are an interaction.
Search probes are exploration, not evidence: confirm a candidate with the
three-trial order-witness check before reporting it.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import ProbeResult
from orderwitness.models.signature import FailureSignature
from orderwitness.probe.classify import Observation, classify
from orderwitness.probe.narrow import narrow
from orderwitness.probe.witness import Runner

DEFAULT_BUDGET = 24
"""Search executions per incident, including the two opening probes."""


class SearchStatus(StrEnum):
    POLLUTER_FOUND = "polluter_found"
    INTERACTION = "interaction"
    BUDGET_EXHAUSTED = "budget_exhausted"
    NOT_REPRODUCIBLE = "not_reproducible"
    VICTIM_FAILS_ALONE = "victim_fails_alone"


class Probe(StrictModel):
    """One exploratory replay and how the victim fared in it."""

    index: int
    order: tuple[str, ...]
    observation: Observation
    wall_ms: int
    image: str | None = None


class SearchReport(StrictModel):
    """Every probe of one polluter search, and the 1-minimal prefix it reached."""

    victim: str
    target: FailureSignature
    captured: tuple[str, ...]
    budget: int = Field(ge=2)
    status: SearchStatus
    minimal: tuple[str, ...]
    probes: tuple[Probe, ...]

    @property
    def polluter(self) -> str | None:
        return self.minimal[0] if self.status is SearchStatus.POLLUTER_FOUND else None


def search_polluter(
    runner: Runner,
    project: Path,
    order: Sequence[str],
    target: FailureSignature,
    *,
    budget: int = DEFAULT_BUDGET,
) -> SearchReport:
    """Narrow ``order``, whose last node is the victim, to a 1-minimal failing prefix."""
    captured = tuple(order)
    if len(captured) < 2:
        raise ValueError("the captured order needs at least one predecessor and the victim")
    if budget < 2:
        raise ValueError("budget must cover the captured order and the victim alone")
    victim, predecessors = captured[-1], captured[:-1]
    probes: list[Probe] = []

    def replay(candidate: tuple[str, ...]) -> ProbeResult:
        receipt = runner.run(project, candidate)
        observation = classify(receipt, victim, target, require_clean_predecessors=False)
        probes.append(
            Probe(
                index=len(probes),
                order=candidate,
                observation=observation,
                wall_ms=receipt.wall_ms,
                image=receipt.image,
            )
        )
        return observation.result

    def report(status: SearchStatus, minimal: tuple[str, ...]) -> SearchReport:
        return SearchReport(
            victim=victim,
            target=target,
            captured=captured,
            budget=budget,
            status=status,
            minimal=minimal,
            probes=tuple(probes),
        )

    if replay(captured) is not ProbeResult.TARGET_FAIL:
        return report(SearchStatus.NOT_REPRODUCIBLE, ())
    if replay((victim,)) is not ProbeResult.PASS:
        return report(SearchStatus.VICTIM_FAILS_ALONE, ())

    narrowing = narrow(
        predecessors,
        lambda subset: replay((*subset, victim)) is ProbeResult.TARGET_FAIL,
        budget=budget - len(probes),
    )
    if narrowing.exhausted:
        status = SearchStatus.BUDGET_EXHAUSTED
    elif len(narrowing.minimal) == 1:
        status = SearchStatus.POLLUTER_FOUND
    else:
        status = SearchStatus.INTERACTION
    return report(status, narrowing.minimal)
