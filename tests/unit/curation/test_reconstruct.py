import pytest

from orderwitness.curation import reconstruct_order
from orderwitness.curation.reconstruct import sampled_order

COLLECTED = [f"t.py::test_{i}" for i in range(20)]
P, V = "t.py::test_3", "t.py::test_17"


def test_order_holds_the_pair_and_the_requested_number_of_others() -> None:
    order = reconstruct_order(COLLECTED, P, V, unrelated=8, seed=1)
    assert len(order) == 10
    assert order[-1] == V
    assert order.count(P) == 1
    assert len(set(order)) == len(order)
    assert set(order) <= set(COLLECTED)


def test_order_is_reproducible_by_seed_and_varies_across_seeds() -> None:
    assert reconstruct_order(COLLECTED, P, V, unrelated=8, seed=1) == reconstruct_order(
        COLLECTED, P, V, unrelated=8, seed=1
    )
    orders = {reconstruct_order(COLLECTED, P, V, unrelated=8, seed=s) for s in range(10)}
    assert len(orders) > 1


def test_polluter_position_varies_across_seeds() -> None:
    positions = {
        reconstruct_order(COLLECTED, P, V, unrelated=8, seed=s).index(P) for s in range(30)
    }
    assert len(positions) > 3


def test_zero_unrelated_gives_the_bare_pair() -> None:
    assert reconstruct_order(COLLECTED, P, V, unrelated=0, seed=5) == (P, V)


@pytest.mark.parametrize(
    ("polluter", "victim", "unrelated", "message"),
    [
        (P, P, 3, "different"),
        ("t.py::gone", V, 3, "not in the collection"),
        (P, V, 19, "between 0 and 18"),
        (P, V, -1, "between 0 and 18"),
    ],
)
def test_rejects_impossible_requests(
    polluter: str, victim: str, unrelated: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        reconstruct_order(COLLECTED, polluter, victim, unrelated=unrelated, seed=0)


def test_a_sampled_order_ends_with_the_victim_and_is_reproducible_by_seed() -> None:
    order = sampled_order(COLLECTED, V, unrelated=12, seed=301)
    assert order == sampled_order(COLLECTED, V, unrelated=12, seed=301)
    assert len(order) == len(set(order)) == 13
    assert order[-1] == V
    assert set(order) <= set(COLLECTED)


@pytest.mark.parametrize(
    ("victim", "unrelated", "message"),
    [("t.py::gone", 3, "not in the collection"), (V, 20, "between 0 and 19"), (V, -1, "between")],
)
def test_a_sampled_order_rejects_impossible_requests(
    victim: str, unrelated: int, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        sampled_order(COLLECTED, victim, unrelated=unrelated, seed=0)
