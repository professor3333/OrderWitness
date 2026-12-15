"""The fixed policy: the decisions the controller takes itself, before any model is asked.

They are the blueprint's cheap path. A job first checks its references (the victim alone,
then the captured order), then narrows the captured order to one polluter the way ranked
search does: the static reading's suspect tiers first, then order-preserving narrowing.
On the witnessed pair it first replays the pair once more, observing which of the project's
attributes changed before the victim, and the broker issues each as a state handle (ADR
0020). It then restores the handles the polluter writes, one at a time in the order
:func:`restore_order` gives, and submits the mechanism when one rescues the victim. When
the polluter writes several, a model, if the job has one, chooses which to restore
instead; it sees every policy step.

Policy decisions are typed :class:`Decision` objects and go through the same registry and
handlers as a model's, so they are checked and paid for the same way.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence

from orderwitness.controller.pack import StateOption
from orderwitness.tools.actions import (
    AloneArgs,
    ClaimLevel,
    MechanismClaim,
    ObserveArgs,
    PairArgs,
    ProbeDecision,
    ProbeRecipe,
    RestoreArgs,
    SubmitDecision,
    Tool,
    WitnessClaim,
)

_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
_GENERIC = frozenset({"test", "tests", "py"})
"""Words every node ID shares, which say nothing about one victim."""


def words(text: str) -> frozenset[str]:
    """The lowercase words of a name or node ID, split at case changes and punctuation.

    ``TestLinuxNoXDG::test_noxdg_cache`` gives linux, no, xdg, noxdg and cache; words every
    test shares, and single letters, are left out.
    """
    found = (word.lower() for word in _WORD.findall(text))
    return frozenset(word for word in found if len(word) > 1 and word not in _GENERIC)


def restore_order(
    options: Sequence[StateOption], victim: str, named: Collection[str]
) -> tuple[StateOption, ...]:
    """The polluter's handles in the order the fixed policy restores them.

    The blueprint's ranking (§13): a key the victim's code names as a string literal first,
    then by how many words of the key's name its node ID shares, then in issue order. The
    order changes only which restore is paid for first, never which handles are issued.
    """
    victim_words = words(victim)

    def rank(indexed: tuple[int, StateOption]) -> tuple[int, int, int]:
        index, option = indexed
        name = option.handle.name
        return (name not in named, -len(words(name) & victim_words), index)

    return tuple(option for _, option in sorted(enumerate(options), key=rank))


def alone(victim: int) -> ProbeDecision:
    return ProbeDecision(
        action=Tool.PROBE,
        args=AloneArgs(recipe=ProbeRecipe.ALONE, victim_id=victim),
        prediction="the victim passes alone",
    )


def captured(predecessors: int, victim: int) -> ProbeDecision:
    return ProbeDecision(
        action=Tool.PROBE,
        args=PairArgs(
            recipe=ProbeRecipe.PAIR, victim_id=victim, ordered_ids=tuple(range(predecessors))
        ),
        prediction="the victim fails after the captured order, as in the incident",
    )


def pair(polluter: int, victim: int) -> ProbeDecision:
    return ProbeDecision(
        action=Tool.PROBE,
        args=PairArgs(recipe=ProbeRecipe.PAIR, victim_id=victim, ordered_ids=(polluter,)),
        prediction=f"the victim fails after test {polluter} alone",
    )


def observe(polluter: int, victim: int) -> ProbeDecision:
    """The witnessed pair again, observing which attributes changed before the victim."""
    return ProbeDecision(
        action=Tool.PROBE,
        args=ObserveArgs(recipe=ProbeRecipe.OBSERVE, victim_id=victim, ordered_ids=(polluter,)),
        prediction=f"the victim fails after test {polluter} again, while it is observed",
    )


def subset(tests: Sequence[int], victim: int) -> ProbeDecision:
    """Some of the earlier tests, in captured order, then the victim: one narrowing step."""
    if len(tests) == 1:
        return pair(tests[0], victim)
    return ProbeDecision(
        action=Tool.PROBE,
        args=PairArgs(recipe=ProbeRecipe.PAIR, victim_id=victim, ordered_ids=tuple(tests)),
        prediction=f"the victim fails after these {len(tests)} earlier tests",
    )


def restore(polluter: int, victim: int, handle: str) -> ProbeDecision:
    return ProbeDecision(
        action=Tool.PROBE,
        args=RestoreArgs(
            recipe=ProbeRecipe.RESTORE, victim_id=victim, ordered_ids=(polluter,), handle=handle
        ),
        prediction=f"restoring {handle} after test {polluter} rescues the victim",
    )


def witness(polluter: int, victim: int, evidence: Sequence[str]) -> SubmitDecision:
    return SubmitDecision(
        action=Tool.SUBMIT,
        args=WitnessClaim(
            claim_level=ClaimLevel.ORDER_WITNESS,
            polluter=polluter,
            victim=victim,
            span_ids=(),
            evidence_ids=tuple(evidence),
        ),
        short_reason="the best pair the search witnessed",
    )


def mechanism(polluter: int, victim: int, handle: str, evidence: Sequence[str]) -> SubmitDecision:
    return SubmitDecision(
        action=Tool.SUBMIT,
        args=MechanismClaim(
            claim_level=ClaimLevel.MECHANISM,
            polluter=polluter,
            victim=victim,
            handle=handle,
            span_ids=(),
            evidence_ids=tuple(evidence),
        ),
        short_reason="the pair failed and restoring this handle the polluter writes rescued it",
    )
