"""The mechanism check: is one shared value the reason the polluter breaks the victim?

Five arms run in a seeded, shuffled schedule, ``trials_per_arm`` fresh trials each:

======== ==================================================== =============
arm      replay                                               must give
======== ==================================================== =============
alone    victim                                               pass
pair     polluter, victim                                     target_fail
restore  polluter, restore the handle, victim                 pass
sham     polluter, restore an untouched placebo key, victim   target_fail
transfer fresh donor polluter (capture), then a clean victim  target_fail
         with only the captured state applied
======== ==================================================== =============

If alone and pair do not separate, the result is inconclusive. If they do and
every mechanism arm holds, the mechanism is supported. Otherwise only the
order witness stands and the cause stays empty. Captured values never enter
the report.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from pydantic import Field

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import ProbeResult, Verdict
from orderwitness.models.handle import StateHandle, is_placebo, placebo_for
from orderwitness.models.signature import FailureSignature
from orderwitness.probe.classify import InvalidReason, Observation, classify
from orderwitness.probe.witness import TRIALS_PER_ARM, Recipe, Trial, unanimous
from orderwitness.sandbox.intervention import HandleState, Intervention
from orderwitness.sandbox.receipt import RunReceipt
from orderwitness.telemetry.spans import span

EXPECTED: dict[Recipe, ProbeResult] = {
    Recipe.ALONE: ProbeResult.PASS,
    Recipe.PAIR: ProbeResult.TARGET_FAIL,
    Recipe.RESTORE: ProbeResult.PASS,
    Recipe.SHAM: ProbeResult.TARGET_FAIL,
    Recipe.TRANSFER: ProbeResult.TARGET_FAIL,
}
MECHANISM_ARMS = (Recipe.RESTORE, Recipe.SHAM, Recipe.TRANSFER)


class MechanismRunner(Protocol):
    def run(
        self, project: Path, order: Sequence[str], intervention: Intervention | None = None
    ) -> RunReceipt: ...

    def capture(
        self, project: Path, order: Sequence[str], handle: StateHandle, node: str
    ) -> tuple[RunReceipt, HandleState | None]: ...


class MechanismReport(StrictModel):
    """Every trial of one five-arm mechanism check, in the order it ran."""

    polluter: str
    victim: str
    target: FailureSignature
    handle: StateHandle
    seed: int
    trials_per_arm: int = Field(ge=1)
    trials: tuple[Trial, ...]

    def results(self, recipe: Recipe) -> tuple[ProbeResult, ...]:
        return tuple(t.observation.result for t in self.trials if t.recipe is recipe)

    def holds(self, recipe: Recipe) -> bool:
        return unanimous(self.results(recipe), EXPECTED[recipe], self.trials_per_arm)

    @property
    def order_witness(self) -> bool:
        return self.holds(Recipe.ALONE) and self.holds(Recipe.PAIR)

    @property
    def verdict(self) -> Verdict:
        if not self.order_witness:
            return Verdict.INCONCLUSIVE
        if all(self.holds(recipe) for recipe in MECHANISM_ARMS):
            return Verdict.MECHANISM_SUPPORTED
        return Verdict.ORDER_WITNESS_ONLY


def mechanism_schedule(seed: int, trials_per_arm: int = TRIALS_PER_ARM) -> tuple[Recipe, ...]:
    """The order the trials run in: every arm ``trials_per_arm`` times, shuffled by ``seed``."""
    if trials_per_arm < 1:
        raise ValueError("trials_per_arm must be at least 1")
    schedule = [recipe for recipe in EXPECTED for _ in range(trials_per_arm)]
    random.Random(seed).shuffle(schedule)  # noqa: S311 - reproducible scheduling, not secrecy
    return tuple(schedule)


def verify_mechanism(
    runner: MechanismRunner,
    project: Path,
    polluter: str,
    victim: str,
    target: FailureSignature,
    handle: StateHandle,
    *,
    seed: int,
    trials_per_arm: int = TRIALS_PER_ARM,
) -> MechanismReport:
    """Run all five arms. Every trial runs, even after a disagreement."""
    if polluter == victim:
        raise ValueError("polluter and victim must be different tests")
    if is_placebo(handle):
        raise ValueError("the sham's placebo key cannot be the handle under test")
    schedule = mechanism_schedule(seed, trials_per_arm)
    arm = _Arms(runner, project, polluter, victim, target, handle)
    with span("ow.verification", {"ow.seed": seed, "ow.trials": len(schedule)}) as traced:
        trials = tuple(_traced_trial(arm, index, recipe) for index, recipe in enumerate(schedule))
        report = MechanismReport(
            polluter=polluter,
            victim=victim,
            target=target,
            handle=handle,
            seed=seed,
            trials_per_arm=trials_per_arm,
            trials=trials,
        )
        traced.set_attribute("ow.verdict", report.verdict.value)
        return report


def _traced_trial(arm: _Arms, index: int, recipe: Recipe) -> Trial:
    with span("ow.trial", {"ow.trial": index, "ow.arm": recipe.value}) as traced:
        trial = arm.run(index, recipe)
        traced.set_attribute("ow.outcome", trial.observation.result.value)
        traced.set_attribute("ow.wall_ms", trial.wall_ms)
        return trial


class _Arms:
    """Runs one trial of a given arm against a fixed pair, target and handle."""

    def __init__(
        self,
        runner: MechanismRunner,
        project: Path,
        polluter: str,
        victim: str,
        target: FailureSignature,
        handle: StateHandle,
    ) -> None:
        self.runner, self.project = runner, project
        self.polluter, self.victim, self.target, self.handle = polluter, victim, target, handle

    def run(self, index: int, recipe: Recipe) -> Trial:
        pair = (self.polluter, self.victim)
        if recipe is Recipe.ALONE:
            return self._trial(index, recipe, self.runner.run(self.project, (self.victim,)))
        if recipe is Recipe.PAIR:
            return self._trial(index, recipe, self.runner.run(self.project, pair))
        if recipe is Recipe.RESTORE:
            receipt = self.runner.run(
                self.project, pair, Intervention("restore", self.handle, self.victim)
            )
            return self._intervened(index, recipe, receipt, "restore")
        if recipe is Recipe.SHAM:
            receipt = self.runner.run(
                self.project, pair, Intervention("restore", placebo_for(self.handle), self.victim)
            )
            return self._intervened(index, recipe, receipt, "restore", must_be_inert=True)
        return self._transfer(index)

    def _transfer(self, index: int) -> Trial:
        donor, state = self.runner.capture(
            self.project, (self.polluter,), self.handle, self.polluter
        )
        donor_clean = classify(donor, self.polluter, self.target).result is ProbeResult.PASS
        captured = any(e.mode == "capture" and e.node == self.polluter for e in donor.interventions)
        if not (donor_clean and captured) or state is None:
            invalid = Observation(result=ProbeResult.INVALID, reason=InvalidReason.DONOR_INVALID)
            return Trial(
                index=index,
                recipe=Recipe.TRANSFER,
                observation=invalid,
                actual_order=donor.actual_order,
                wall_ms=donor.wall_ms,
                image=donor.image,
            )
        receiver = self.runner.run(
            self.project, (self.victim,), Intervention("transfer", self.handle, self.victim, state)
        )
        trial = self._intervened(index, Recipe.TRANSFER, receiver, "transfer")
        return trial.model_copy(update={"wall_ms": donor.wall_ms + receiver.wall_ms})

    def _intervened(
        self,
        index: int,
        recipe: Recipe,
        receipt: RunReceipt,
        mode: str,
        *,
        must_be_inert: bool = False,
    ) -> Trial:
        trial = self._trial(index, recipe, receipt)
        if trial.observation.result is ProbeResult.INVALID:
            return trial
        event = next(
            (e for e in receipt.interventions if e.mode == mode and e.node == self.victim), None
        )
        if event is None:
            reason: InvalidReason | None = InvalidReason.INTERVENTION_MISSING
        elif must_be_inert and event.changed:
            reason = InvalidReason.SHAM_NOT_INERT
        else:
            reason = None
        observation = (
            trial.observation
            if reason is None
            else Observation(result=ProbeResult.INVALID, reason=reason)
        )
        changed = None if event is None else event.changed
        return trial.model_copy(
            update={"observation": observation, "intervention_changed": changed}
        )

    def _trial(self, index: int, recipe: Recipe, receipt: RunReceipt) -> Trial:
        return Trial(
            index=index,
            recipe=recipe,
            observation=classify(receipt, self.victim, self.target),
            actual_order=receipt.actual_order,
            wall_ms=receipt.wall_ms,
            image=receipt.image,
        )
