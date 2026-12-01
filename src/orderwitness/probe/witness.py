"""The order-witness check.

Does a polluter reproducibly turn a passing victim into the target failure?
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from pydantic import Field

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import ProbeResult
from orderwitness.models.signature import FailureSignature
from orderwitness.probe.classify import Observation, classify
from orderwitness.sandbox.receipt import RunReceipt

TRIALS_PER_ARM = 3


class Recipe(StrEnum):
    """A fixed replay recipe. The model never supplies literal commands."""

    ALONE = "alone"
    PAIR = "pair"


def recipe_order(recipe: Recipe, polluter: str, victim: str) -> tuple[str, ...]:
    return (victim,) if recipe is Recipe.ALONE else (polluter, victim)


class Runner(Protocol):
    def run(self, project: Path, order: Sequence[str]) -> RunReceipt: ...


class Trial(StrictModel):
    index: int
    recipe: Recipe
    observation: Observation
    actual_order: tuple[str, ...]
    wall_ms: int
    image: str | None = None


class WitnessReport(StrictModel):
    """Every trial of one order-witness check, in the order it ran."""

    polluter: str
    victim: str
    target: FailureSignature
    seed: int
    trials_per_arm: int = Field(ge=1)
    trials: tuple[Trial, ...]

    def results(self, recipe: Recipe) -> tuple[ProbeResult, ...]:
        return tuple(t.observation.result for t in self.trials if t.recipe is recipe)

    @property
    def established(self) -> bool:
        """V passes alone in every trial and fails with the target after P in every trial."""
        alone, pair = self.results(Recipe.ALONE), self.results(Recipe.PAIR)
        return (
            len(alone) == self.trials_per_arm
            and len(pair) == self.trials_per_arm
            and all(result is ProbeResult.PASS for result in alone)
            and all(result is ProbeResult.TARGET_FAIL for result in pair)
        )


def check_order_witness(
    runner: Runner,
    project: Path,
    polluter: str,
    victim: str,
    target: FailureSignature,
    *,
    seed: int,
    trials_per_arm: int = TRIALS_PER_ARM,
) -> WitnessReport:
    """Run ``trials_per_arm`` fresh trials of each recipe in a seeded shuffled order.

    Every trial runs even after a disagreement, so the report shows the full
    picture rather than the first failure.
    """
    if polluter == victim:
        raise ValueError("polluter and victim must be different tests")
    schedule = [Recipe.ALONE] * trials_per_arm + [Recipe.PAIR] * trials_per_arm
    random.Random(seed).shuffle(schedule)  # noqa: S311 - reproducible scheduling, not secrecy

    trials = []
    for index, recipe in enumerate(schedule):
        receipt = runner.run(project, recipe_order(recipe, polluter, victim))
        trials.append(
            Trial(
                index=index,
                recipe=recipe,
                observation=classify(receipt, victim, target),
                actual_order=receipt.actual_order,
                wall_ms=receipt.wall_ms,
                image=receipt.image,
            )
        )
    return WitnessReport(
        polluter=polluter,
        victim=victim,
        target=target,
        seed=seed,
        trials_per_arm=trials_per_arm,
        trials=tuple(trials),
    )
