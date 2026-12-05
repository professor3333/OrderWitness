import hashlib
from collections.abc import Callable

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from orderwitness.probe.narrow import narrow

ITEMS = tuple(f"t{i:02d}" for i in range(16))


def needs(*required: str) -> Callable[[tuple[str, ...]], bool]:
    return lambda candidate: all(item in candidate for item in required)


def is_subsequence(small: tuple[str, ...], big: tuple[str, ...]) -> bool:
    remaining = iter(big)
    return all(item in remaining for item in small)


@pytest.mark.parametrize("culprit", ITEMS)
def test_finds_a_single_culprit_anywhere_with_few_probes(culprit: str) -> None:
    result = narrow(ITEMS, needs(culprit), budget=24)
    assert result.minimal == (culprit,)
    assert not result.exhausted
    assert result.probes <= 12


def test_keeps_an_interaction_in_its_original_order() -> None:
    result = narrow(ITEMS, needs("t11", "t03"), budget=50)
    assert result.minimal == ("t03", "t11")


def test_handles_a_cleaner_that_breaks_monotonicity() -> None:
    # The failure needs t05, and t09 undoes it when it runs after t05.
    def reproduces(candidate: tuple[str, ...]) -> bool:
        return "t05" in candidate and not (
            "t09" in candidate and candidate.index("t09") > candidate.index("t05")
        )

    # A captured order that reproduces cannot hold the cleaner after the polluter.
    items = tuple(item for item in ITEMS if item != "t09")
    assert narrow(items, reproduces, budget=24).minimal == ("t05",)
    with_early_cleaner = ("t09", *items)
    assert narrow(with_early_cleaner, reproduces, budget=24).minimal == ("t05",)


def test_stops_at_the_budget_with_a_reproducing_result() -> None:
    oracle = needs("t07", "t13")
    result = narrow(ITEMS, oracle, budget=2)
    assert result.exhausted
    assert result.probes == 2
    assert oracle(result.minimal)


def test_never_evaluates_the_same_subsequence_twice() -> None:
    seen: list[tuple[str, ...]] = []

    def oracle(candidate: tuple[str, ...]) -> bool:
        seen.append(candidate)
        return "t10" in candidate

    result = narrow(ITEMS, oracle, budget=50)
    assert len(seen) == len(set(seen)) == result.probes
    assert ITEMS not in seen  # the caller already knows the full order reproduces


def test_single_item_and_zero_budget_are_handled() -> None:
    assert narrow(("only",), needs("only"), budget=5).minimal == ("only",)
    zero = narrow(ITEMS, needs("t00"), budget=0)
    assert (zero.minimal, zero.exhausted, zero.probes) == (ITEMS, True, 0)
    with pytest.raises(ValueError, match="negative"):
        narrow(ITEMS, needs("t00"), budget=-1)


@settings(max_examples=300, deadline=None)
@given(
    size=st.integers(min_value=1, max_value=30),
    data=st.data(),
)
def test_monotone_oracles_yield_exactly_the_required_items(size: int, data: st.DataObject) -> None:
    items = tuple(f"t{i:02d}" for i in range(size))
    required = data.draw(st.sets(st.sampled_from(items), min_size=1, max_size=min(4, size)))
    result = narrow(items, needs(*required), budget=10_000)
    assert not result.exhausted
    assert result.minimal == tuple(item for item in items if item in required)


@settings(max_examples=300, deadline=None)
@given(
    size=st.integers(min_value=2, max_value=24),
    salt=st.text(max_size=8),
    density=st.integers(min_value=1, max_value=99),
)
def test_arbitrary_oracles_give_a_reproducing_one_minimal_subsequence(
    size: int, salt: str, density: int
) -> None:
    items = tuple(f"t{i:02d}" for i in range(size))

    def oracle(candidate: tuple[str, ...]) -> bool:
        if candidate == items:
            return True
        digest = hashlib.sha256((salt + "|".join(candidate)).encode()).digest()
        return digest[0] * 100 // 256 < density  # arbitrary, deterministic, non-monotone

    result = narrow(items, oracle, budget=10_000)
    assert not result.exhausted
    assert oracle(result.minimal)
    assert is_subsequence(result.minimal, items)
    if len(result.minimal) >= 2:
        for index in range(len(result.minimal)):
            assert not oracle(result.minimal[:index] + result.minimal[index + 1 :])


def test_known_outcomes_are_reused_without_charge() -> None:
    items = tuple(range(8))
    calls: list[tuple[int, ...]] = []

    def oracle(candidate: tuple[int, ...]) -> bool:
        calls.append(candidate)
        return 5 in candidate

    first_half, second_half = items[:4], items[4:]
    known = {first_half: False, second_half: True}
    result = narrow(items, oracle, budget=20, known=known)
    assert result.minimal == (5,)
    assert first_half not in calls
    assert second_half not in calls
    assert result.probes == len(calls)


def test_known_outcomes_cannot_contradict_the_full_sequence() -> None:
    with pytest.raises(ValueError, match="does not reproduce"):
        narrow((1, 2), lambda _c: True, budget=4, known={(1, 2): False})
