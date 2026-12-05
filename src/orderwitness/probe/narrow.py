"""Order-preserving delta debugging: shrink a failing prefix to a 1-minimal one.

The search removes contiguous chunks of the prefix while keeping the
remaining tests in their original relative order. It first tries each chunk
on its own, then each complement (everything except one chunk), and refines
the granularity when neither reproduces. Trying complements is what lets the
search cope with interactions and with cleaners that break the monotonicity
plain bisection relies on.

When it finishes within budget, the result is 1-minimal under the oracle:
removing any single remaining test stops the failure. It need not be the
globally shortest reproducing prefix.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Narrowing[T]:
    """The outcome of one narrowing run."""

    minimal: tuple[T, ...]
    """The smallest reproducing subsequence found, in the original order."""
    probes: int
    """Distinct subsequences evaluated; repeated subsequences are answered from a cache."""
    exhausted: bool
    """The budget ran out, so ``minimal`` reproduces but may not be 1-minimal."""


class _BudgetExhaustedError(Exception):
    pass


def narrow[T](
    items: Sequence[T],
    reproduces: Callable[[tuple[T, ...]], bool],
    *,
    budget: int,
    known: Mapping[tuple[T, ...], bool] | None = None,
) -> Narrowing[T]:
    """Shrink ``items`` while ``reproduces`` stays true.

    The caller must already know that the full sequence reproduces; that probe
    is not repeated here. ``known`` holds outcomes the caller has already
    observed, which are reused and cost nothing. Every other distinct
    subsequence costs one unit of ``budget``.
    """
    if budget < 0:
        raise ValueError("budget must not be negative")
    cache: dict[tuple[T, ...], bool] = dict(known or {})
    if cache.get(tuple(items)) is False:
        raise ValueError("known outcomes say the full sequence does not reproduce")
    cache[tuple(items)] = True
    spent = 0

    def test(candidate: tuple[T, ...]) -> bool:
        nonlocal spent
        if candidate not in cache:
            if spent >= budget:
                raise _BudgetExhaustedError
            spent += 1
            cache[candidate] = reproduces(candidate)
        return cache[candidate]

    current = tuple(items)
    granularity = 2
    try:
        while len(current) >= 2:
            chunks = _split(current, granularity)
            reduced = next((chunk for chunk in chunks if test(chunk)), None)
            if reduced is not None:
                current, granularity = reduced, 2
                continue
            complements = (_without(chunks, index) for index in range(len(chunks)))
            reduced = next((rest for rest in complements if test(rest)), None)
            if reduced is not None:
                current, granularity = reduced, max(granularity - 1, 2)
                continue
            if granularity >= len(current):
                break
            granularity = min(len(current), granularity * 2)
    except _BudgetExhaustedError:
        return Narrowing(current, spent, exhausted=True)
    return Narrowing(current, spent, exhausted=False)


def _split[T](items: tuple[T, ...], parts: int) -> list[tuple[T, ...]]:
    """``parts`` contiguous chunks of near-equal size, in order."""
    size, extra = divmod(len(items), parts)
    chunks, start = [], 0
    for index in range(parts):
        end = start + size + (1 if index < extra else 0)
        chunks.append(items[start:end])
        start = end
    return [chunk for chunk in chunks if chunk]


def _without[T](chunks: list[tuple[T, ...]], index: int) -> tuple[T, ...]:
    return tuple(
        item for position, chunk in enumerate(chunks) if position != index for item in chunk
    )
