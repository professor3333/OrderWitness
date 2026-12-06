"""Replay a bundle offline and compare the outcome with its signed verdict.

A replay is the maintainer's own check. It is never signed and never changes
the verdict: it reports whether the same arms, against the same source tree,
reach the same conclusion here.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any

from orderwitness.bundle.manifest import Bundle, BundleName
from orderwitness.bundle.recipe import ReplayRecipe
from orderwitness.models.base import StrictModel
from orderwitness.models.candidate import Sha256Hex
from orderwitness.models.enums import ProbeResult, Verdict
from orderwitness.models.incident import Workspace
from orderwitness.probe.mechanism import (
    EXPECTED,
    MechanismReport,
    MechanismRunner,
    verify_mechanism,
)
from orderwitness.probe.witness import Recipe
from orderwitness.sandbox.container import ContainerRunner
from orderwitness.tree import tree_digest


class ReplayStatus(StrEnum):
    REPRODUCED = "reproduced"
    """The replay reached the signed verdict."""
    DIFFERENT = "different"
    """The replay reached another verdict."""
    PROJECT_MISMATCH = "project_mismatch"
    """The project is not the source tree the verdict is about, so nothing ran."""
    NOTHING_TO_REPLAY = "nothing_to_replay"
    """A stale verdict has no trials to repeat."""


class ArmComparison(StrictModel):
    arm: Recipe
    expected: ProbeResult
    signed: tuple[ProbeResult, ...]
    replayed: tuple[ProbeResult, ...]


class ReplayReport(StrictModel):
    bundle: BundleName
    candidate_digest: Sha256Hex
    signed_verdict: Verdict
    status: ReplayStatus
    project_tree: Sha256Hex
    replayed_verdict: Verdict | None = None
    seed: int | None = None
    images: tuple[str, ...] = ()
    same_image: bool | None = None
    """Whether every replayed trial ran in the image the verifier used."""
    arms: tuple[ArmComparison, ...] = ()
    report: MechanismReport | None = None


def replay_runner(recipe: ReplayRecipe, image: str) -> ContainerRunner:
    """A container runner configured as the verifier's was, in ``image``."""
    return ContainerRunner(
        image=image,
        hash_seed=recipe.runner.hash_seed or "0",
        disabled_plugins=recipe.runner.disabled_plugins,
        project_environment=recipe.runner.environment,
        scratch_copy=recipe.runner.workspace is Workspace.SCRATCH_COPY,
    )


def replay_bundle(
    bundle: Bundle, project: Path, runner: MechanismRunner | None, *, seed: int | None = None
) -> ReplayReport:
    """Repeat the bundle's five arms against ``project``. Uses the verdict's own seed by default.

    ``runner`` may be None only for a stale verdict, which has nothing to run.
    """
    statement = bundle.signed.statement
    candidate = statement.candidate
    observed = tree_digest(project).sha256

    def result(status: ReplayStatus, **fields: Any) -> ReplayReport:
        return ReplayReport(
            bundle=bundle.manifest.name,
            candidate_digest=statement.candidate_digest,
            signed_verdict=statement.verdict,
            project_tree=observed,
            status=status,
            **fields,
        )

    recipe, signed = bundle.manifest.replay, statement.report
    if recipe is None or signed is None:
        return result(ReplayStatus.NOTHING_TO_REPLAY)
    if observed != candidate.project_tree:
        return result(ReplayStatus.PROJECT_MISMATCH)
    if runner is None:
        raise ValueError("replaying a verdict's trials needs a runner")
    chosen = recipe.seed if seed is None else seed
    report = verify_mechanism(
        runner,
        project,
        candidate.polluter,
        candidate.incident.victim,
        candidate.incident.signature,
        candidate.handle,
        seed=chosen,
        trials_per_arm=recipe.trials_per_arm,
    )
    images = tuple(sorted({t.image for t in report.trials if t.image is not None}))
    return result(
        (
            ReplayStatus.REPRODUCED
            if report.verdict is statement.verdict
            else ReplayStatus.DIFFERENT
        ),
        replayed_verdict=report.verdict,
        seed=chosen,
        images=images,
        same_image=images == (candidate.image,),
        arms=tuple(
            ArmComparison(
                arm=arm,
                expected=expected,
                signed=signed.results(arm),
                replayed=report.results(arm),
            )
            for arm, expected in EXPECTED.items()
        ),
        report=report,
    )
