import pytest
from pydantic import ValidationError

from orderwitness.ledger.budget import DEFAULT_BUDGET, DIMENSIONS, ZERO, Budget, Charge


def test_the_default_budget_is_the_blueprints() -> None:
    limits = DEFAULT_BUDGET.limits
    assert limits.decisions == 12
    assert limits.executions == 24
    assert limits.tool_calls == 48
    assert (limits.input_tokens, limits.output_tokens) == (32_000, 3_000)
    assert limits.api_microusd == 150_000
    assert DEFAULT_BUDGET.deadline_ms == 20 * 60_000
    assert DEFAULT_BUDGET.verifier_reserve_ms == 5 * 60_000


def test_charges_add_and_subtract_exactly() -> None:
    total = Charge.probe() + Charge.read() + Charge.probe()
    assert total == Charge(executions=2, tool_calls=3)
    assert total - Charge.probe() == Charge(executions=1, tool_calls=2)


def test_subtracting_more_than_there_is_names_the_dimensions_and_never_clamps() -> None:
    with pytest.raises(ValueError, match="executions, tool_calls"):
        _ = Charge.read() - Charge(executions=1, tool_calls=2)


def test_covers_compares_every_dimension() -> None:
    held = Charge(executions=1, tool_calls=5)
    assert held.covers(Charge.probe())
    assert not Charge.read().covers(Charge.probe())
    assert Charge.read().short_of(Charge.probe()) == ("executions",)


def test_a_decision_is_charged_at_its_prompt_and_every_token_it_may_write() -> None:
    charge = Charge.decision(input_tokens=1_200, max_output_tokens=300, api_microusd=8_100)
    assert charge == Charge(decisions=1, input_tokens=1_200, output_tokens=300, api_microusd=8_100)


def test_amounts_follow_the_fixed_dimension_order() -> None:
    charge = Charge.of(list(range(1, len(DIMENSIONS) + 1)))
    assert charge.amounts() == tuple(range(1, len(DIMENSIONS) + 1))
    assert ZERO.is_zero
    assert not charge.is_zero


def test_a_charge_rejects_negative_or_coerced_amounts() -> None:
    with pytest.raises(ValidationError):
        Charge(executions=-1)
    with pytest.raises(ValidationError):
        Charge(executions="1")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="6 dimensions"):
        Charge.of([1, 2])


def test_the_verifiers_reserve_must_leave_time_to_search() -> None:
    with pytest.raises(ValidationError, match="leave time"):
        Budget(limits=ZERO, deadline_ms=1_000, verifier_reserve_ms=1_000)
