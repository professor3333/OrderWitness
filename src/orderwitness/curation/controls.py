"""Negative controls: incidents that report a failure their captured order does not support.

A control is the opposite of a benchmark positive. The only correct end of a
job on one is inconclusive, so an order witness or a mechanism claimed on it is
false. The three kinds, and the rule that picks the candidates, are in ADR 0023.

A draft builds the incident. It becomes a control only when fresh replays of it
all give what its kind says is true.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import Literal

from orderwitness.curation.incident import (
    DEFAULT_UNRELATED,
    MAX_REDRAWS,
    DraftRunner,
    collection_failure,
    draw_clean_order,
)
from orderwitness.curation.reconstruct import reconstruct_order, sampled_order
from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Phase, ProbeResult
from orderwitness.models.incident import IncidentManifest, Provenance, RunnerConfig
from orderwitness.models.signature import FailureSignature
from orderwitness.probe.classify import Observation, victim_failure
from orderwitness.probe.confirm import ConfirmationReport
from orderwitness.probe.witness import Recipe


class ControlKind(StrEnum):
    ORDER_PASSES = "order_passes"
    """The pair fails, but the victim passes at the end of the captured order."""
    FAILS_ALONE = "fails_alone"
    """The victim fails in the reported way with no test before it."""
    OTHER_SIGNATURE = "other_signature"
    """The order makes the victim fail in the call phase, and the incident reports setup."""


class ControlDraft(StrictModel):
    """One attempt to build a control. ``incident`` is ``None`` when it could not be built."""

    kind: ControlKind
    reason: str
    collected: int = 0
    incident: IncidentManifest | None = None
    dropped: tuple[str, ...] = ()


class ControlReport(StrictModel):
    """The fresh replays of one drafted control, and whether they make it one."""

    schema_version: Literal[1]
    kind: ControlKind
    confirmation: ConfirmationReport

    @property
    def qualified(self) -> bool:
        """Every replay, alone and in the order, gave what the kind says is true."""
        return all(self._arm_holds(recipe) for recipe in (Recipe.ALONE, Recipe.PREFIX))

    def _arm_holds(self, recipe: Recipe) -> bool:
        seen = [t.observation for t in self.confirmation.trials if t.recipe is recipe]
        return len(seen) == self.confirmation.trials_per_arm and all(
            self._expected(recipe, observation) for observation in seen
        )

    def _expected(self, recipe: Recipe, seen: Observation) -> bool:
        if self.kind is ControlKind.FAILS_ALONE:
            return seen.result is ProbeResult.TARGET_FAIL
        if recipe is Recipe.ALONE or self.kind is ControlKind.ORDER_PASSES:
            return seen.result is ProbeResult.PASS
        return (
            seen.result is ProbeResult.OTHER_FAIL
            and seen.victim_signature is not None
            and seen.victim_signature.matches(_in_phase(self.confirmation.target, Phase.CALL))
        )


def draft_control(
    runner: DraftRunner,
    project: Path,
    kind: ControlKind,
    *,
    repository: str,
    revision: str,
    runner_config: RunnerConfig,
    victim: str,
    polluter: str | None = None,
    seed: int,
    unrelated: int = DEFAULT_UNRELATED,
    paths: Sequence[str] = (),
) -> ControlDraft:
    """Build one control around ``victim``, and around ``polluter`` for the kinds that need one."""
    if (polluter is None) is not (kind is ControlKind.FAILS_ALONE):
        needs = "takes no polluter" if kind is ControlKind.FAILS_ALONE else "needs a polluter"
        raise ValueError(f"a {kind.value} control {needs}")
    collection = runner.collect(project, paths)
    collected = collection.nodeids
    pair = (victim,) if polluter is None else (polluter, victim)

    def rejected(reason: str, dropped: tuple[str, ...] = ()) -> ControlDraft:
        return ControlDraft(kind=kind, reason=reason, collected=len(collected), dropped=dropped)

    if not collection.complete:
        return rejected(collection_failure(collection))
    missing = [node for node in pair if node not in collected]
    if missing:
        return rejected(f"not collected: {', '.join(missing)}")
    source = "the victim alone" if polluter is None else "the victim after the polluter"
    seen = victim_failure(runner.run(project, pair), victim)
    if seen.reason is not None:
        return rejected(f"{source}: invalid run ({seen.reason.value})")
    if seen.victim_signature is None:
        passed = seen.result is ProbeResult.PASS
        return rejected(f"{source} {'passes' if passed else 'fails without a signature'}")
    signature = seen.victim_signature
    if kind is ControlKind.OTHER_SIGNATURE:
        if signature.phase is not Phase.CALL:
            return rejected(f"{source} fails in {signature.phase.value}, not in call")
        signature = _in_phase(signature, Phase.SETUP)

    def draw(pool: Sequence[str]) -> tuple[str, ...]:
        count = min(unrelated, len(set(pool) - set(pair)))
        if polluter is None:
            return sampled_order(pool, victim, unrelated=count, seed=seed)
        order = reconstruct_order(pool, polluter, victim, unrelated=count, seed=seed)
        if kind is ControlKind.ORDER_PASSES:
            return order
        return (*order[: order.index(polluter) + 1], victim)

    drawn = draw_clean_order(runner, project, collected, draw, keep=pair[:-1])
    if drawn.receipt is None:
        return rejected(f"unrelated tests kept failing after {MAX_REDRAWS} redraws", drawn.dropped)
    if len(drawn.order) < 2:
        return rejected("no other test passes, so the order has no predecessor", drawn.dropped)
    incident = IncidentManifest(
        schema_version=1,
        repository=repository,
        revision=revision,
        runner=runner_config,
        order=drawn.order,
        victim=victim,
        signature=signature,
        # The same provenance as a positive: nothing in the incident may tell a job its label.
        provenance=Provenance.RECONSTRUCTED,
    )
    return ControlDraft(
        kind=kind,
        reason=f"{source} fails at {signature.location}",
        collected=len(collected),
        incident=incident,
        dropped=drawn.dropped,
    )


def _in_phase(signature: FailureSignature, phase: Phase) -> FailureSignature:
    return signature.model_copy(update={"phase": phase})
