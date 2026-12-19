"""Building benchmark incidents from known order-dependent pairs."""

from __future__ import annotations

import random
from collections.abc import Sequence


def reconstruct_order(
    collected: Sequence[str], polluter: str, victim: str, *, unrelated: int, seed: int
) -> tuple[str, ...]:
    """A plausible failing order around a known pair, for an incident labelled reconstructed.

    ``unrelated`` other tests are sampled from the collection in a random
    order, as a randomizing test-order plugin would run them; the polluter is
    inserted at a random position and the victim comes last. A reconstructed
    order only qualifies once a clean replay of it fails with the target.
    """
    if polluter == victim:
        raise ValueError("polluter and victim must be different tests")
    missing = [nodeid for nodeid in (polluter, victim) if nodeid not in collected]
    if missing:
        raise ValueError(f"not in the collection: {missing}")
    others = [nodeid for nodeid in dict.fromkeys(collected) if nodeid not in (polluter, victim)]
    if not 0 <= unrelated <= len(others):
        raise ValueError(f"unrelated must be between 0 and {len(others)}")
    rng = random.Random(seed)  # noqa: S311 - reproducible curation, not secrecy
    chosen = rng.sample(others, unrelated)
    position = rng.randint(0, unrelated)
    return (*chosen[:position], polluter, *chosen[position:], victim)


def sampled_order(
    collected: Sequence[str], victim: str, *, unrelated: int, seed: int
) -> tuple[str, ...]:
    """``unrelated`` other tests in a random order, then the victim: an order with no known pair."""
    if victim not in collected:
        raise ValueError(f"not in the collection: {[victim]}")
    others = [nodeid for nodeid in dict.fromkeys(collected) if nodeid != victim]
    if not 0 <= unrelated <= len(others):
        raise ValueError(f"unrelated must be between 0 and {len(others)}")
    rng = random.Random(seed)  # noqa: S311 - reproducible curation, not secrecy
    return (*rng.sample(others, unrelated), victim)
