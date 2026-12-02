"""The order-witness check.

Does a polluter reproducibly turn a passing victim into the target failure?
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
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
    PREFIX = "prefix"
    RESTORE = "restore"
    SHAM = "sham"
    TRANSFER = "transfer"


def recipe_order(recipe: Recipe, polluter: str, victim: str) -> tuple[str, ...]:
    """The order a two-test recipe replays."""
    if recipe not in (Recipe.ALONE, Recipe.PAIR):
        raise ValueError(f"the {recipe.value} recipe is not a plain two-test replay")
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
    intervention_changed: bool | None = None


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
        return unanimous(self.results(Recipe.ALONE), ProbeResult.PASS, self.trials_per_arm) and (
            unanimous(self.results(Recipe.PAIR), ProbeResult.TARGET_FAIL, self.trials_per_arm)
        )


def unanimous(results: Sequence[ProbeResult], expected: ProbeResult, trials: int) -> bool:
    """Exactly ``trials`` results, every one of them ``expected``."""
    return len(results) == trials and all(result is expected for result in results)


def run_schedule(
    runner: Runner,
    project: Path,
    arms: Mapping[Recipe, tuple[str, ...]],
    victim: str,
    target: FailureSignature,
    *,
    seed: int,
    trials_per_arm: int,
) -> tuple[Trial, ...]:
    """Run ``trials_per_arm`` fresh trials of each arm in a seeded shuffled order.

    Every trial runs even after a disagreement, so a report shows the full
    picture rather than the first failure.
    """
    if trials_per_arm < 1:
        raise ValueError("trials_per_arm must be at least 1")
    schedule = [recipe for recipe in arms for _ in range(trials_per_arm)]
    random.Random(seed).shuffle(schedule)  # noqa: S311 - reproducible scheduling, not secrecy
    trials = []
    for index, recipe in enumerate(schedule):
        receipt = runner.run(project, arms[recipe])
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
    return tuple(trials)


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
    """Run the victim alone and after the polluter, ``trials_per_arm`` fresh trials each."""
    if polluter == victim:
        raise ValueError("polluter and victim must be different tests")
    arms = {
        recipe: recipe_order(recipe, polluter, victim) for recipe in (Recipe.ALONE, Recipe.PAIR)
    }
    trials = run_schedule(
        runner, project, arms, victim, target, seed=seed, trials_per_arm=trials_per_arm
    )
    return WitnessReport(
        polluter=polluter,
        victim=victim,
        target=target,
        seed=seed,
        trials_per_arm=trials_per_arm,
        trials=trials,
    )
