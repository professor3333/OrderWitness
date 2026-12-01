"""Confirm an incident before investigating it.

The first observation is deterministic and needs no model: the victim must
pass alone and the captured order must fail with the incident's target
signature. If either disagrees, the incident is not reproducible here.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import ProbeResult
from orderwitness.models.incident import IncidentManifest
from orderwitness.models.signature import FailureSignature
from orderwitness.probe.witness import (
    TRIALS_PER_ARM,
    Recipe,
    Runner,
    Trial,
    run_schedule,
    unanimous,
)


class ConfirmationReport(StrictModel):
    """Every trial of one incident confirmation, in the order it ran."""

    incident_digest: str
    victim: str
    order: tuple[str, ...]
    target: FailureSignature
    seed: int
    trials_per_arm: int = Field(ge=1)
    trials: tuple[Trial, ...]

    def results(self, recipe: Recipe) -> tuple[ProbeResult, ...]:
        return tuple(t.observation.result for t in self.trials if t.recipe is recipe)

    @property
    def confirmed(self) -> bool:
        """V passes alone every time and the captured order fails with the target every time."""
        return unanimous(self.results(Recipe.ALONE), ProbeResult.PASS, self.trials_per_arm) and (
            unanimous(self.results(Recipe.PREFIX), ProbeResult.TARGET_FAIL, self.trials_per_arm)
        )


def confirm_incident(
    runner: Runner,
    project: Path,
    manifest: IncidentManifest,
    *,
    seed: int,
    trials_per_arm: int = TRIALS_PER_ARM,
) -> ConfirmationReport:
    """Replay the victim alone and the full captured order, ``trials_per_arm`` times each.

    Every predecessor in the captured order must pass all of its phases for a
    prefix trial to count, as in every other replay.
    """
    arms = {Recipe.ALONE: (manifest.victim,), Recipe.PREFIX: manifest.order}
    trials = run_schedule(
        runner,
        project,
        arms,
        manifest.victim,
        manifest.signature,
        seed=seed,
        trials_per_arm=trials_per_arm,
    )
    return ConfirmationReport(
        incident_digest=manifest.digest(),
        victim=manifest.victim,
        order=manifest.order,
        target=manifest.signature,
        seed=seed,
        trials_per_arm=trials_per_arm,
        trials=trials,
    )
