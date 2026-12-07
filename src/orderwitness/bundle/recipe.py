"""A declarative replay recipe: exactly what each arm runs, derived from a signed verdict."""

from __future__ import annotations

from typing import Literal

from orderwitness.models.base import StrictModel
from orderwitness.models.candidate import Sha256Hex
from orderwitness.models.enums import ProbeResult
from orderwitness.models.handle import StateHandle, placebo_for
from orderwitness.models.incident import GitSha, ImageDigest, NodeId, RepositoryUrl, RunnerConfig
from orderwitness.probe.mechanism import EXPECTED, mechanism_schedule
from orderwitness.probe.witness import Recipe
from orderwitness.verifier.manifest import VerdictStatement


class ReplayRun(StrictModel):
    """One fresh process: an exact node order, optionally with one intervention at a boundary."""

    order: tuple[NodeId, ...]
    intervention: Literal["restore", "transfer", "capture"] | None = None
    handle: StateHandle | None = None
    at: NodeId | None = None
    """Restore and transfer act before this node's setup; capture acts after its teardown."""


class ReplayArm(StrictModel):
    arm: Recipe
    expected: ProbeResult
    runs: tuple[ReplayRun, ...]


class ReplayRecipe(StrictModel):
    repository: RepositoryUrl
    revision: GitSha
    image: ImageDigest
    project_tree: Sha256Hex
    runner: RunnerConfig
    seed: int
    trials_per_arm: int
    schedule: tuple[Recipe, ...]
    arms: tuple[ReplayArm, ...]


def replay_recipe(statement: VerdictStatement) -> ReplayRecipe | None:
    """The recipe behind ``statement``'s trials; None for a stale verdict, which has none."""
    report = statement.report
    if report is None:
        return None
    candidate = statement.candidate
    polluter, victim, handle = candidate.polluter, candidate.incident.victim, candidate.handle
    runs: dict[Recipe, tuple[ReplayRun, ...]] = {
        Recipe.ALONE: (ReplayRun(order=(victim,)),),
        Recipe.PAIR: (ReplayRun(order=(polluter, victim)),),
        Recipe.RESTORE: (
            ReplayRun(order=(polluter, victim), intervention="restore", handle=handle, at=victim),
        ),
        Recipe.SHAM: (
            ReplayRun(
                order=(polluter, victim),
                intervention="restore",
                handle=placebo_for(handle),
                at=victim,
            ),
        ),
        Recipe.TRANSFER: (
            ReplayRun(order=(polluter,), intervention="capture", handle=handle, at=polluter),
            ReplayRun(order=(victim,), intervention="transfer", handle=handle, at=victim),
        ),
    }
    return ReplayRecipe(
        repository=candidate.incident.repository,
        revision=candidate.incident.revision,
        image=candidate.image,
        project_tree=candidate.project_tree,
        runner=candidate.incident.runner,
        seed=report.seed,
        trials_per_arm=report.trials_per_arm,
        schedule=mechanism_schedule(report.seed, report.trials_per_arm),
        arms=tuple(
            ReplayArm(arm=arm, expected=expected, runs=runs[arm])
            for arm, expected in EXPECTED.items()
        ),
    )
