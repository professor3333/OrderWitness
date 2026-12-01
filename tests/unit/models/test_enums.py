from enum import StrEnum

import pytest
from pydantic import ValidationError

from orderwitness.models import Outcome, Phase, ProbeResult, StrictModel, Verdict


@pytest.mark.parametrize(
    ("enum", "wire_values"),
    [
        (Phase, ["setup", "call", "teardown"]),
        (Outcome, ["passed", "failed", "skipped", "xfailed", "xpassed"]),
        (ProbeResult, ["pass", "target_fail", "other_fail", "invalid"]),
        (
            Verdict,
            [
                "mechanism_supported",
                "order_witness_only",
                "inconclusive",
                "unsupported",
                "stale",
                "cancelled",
                "policy_denied",
            ],
        ),
    ],
)
def test_wire_values_are_stable(enum: type[StrEnum], wire_values: list[str]) -> None:
    assert [member.value for member in enum] == wire_values


class _Example(StrictModel):
    phase: Phase
    count: int


def test_strict_model_parses_enum_from_json() -> None:
    assert _Example.model_validate_json('{"phase": "call", "count": 1}').phase is Phase.CALL


def test_strict_model_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        _Example.model_validate_json('{"phase": "call", "count": 1, "note": "x"}')


def test_strict_model_does_not_coerce_types() -> None:
    with pytest.raises(ValidationError, match="int_type"):
        _Example.model_validate_json('{"phase": "call", "count": "1"}')


def test_strict_model_is_immutable() -> None:
    example = _Example(phase=Phase.SETUP, count=1)
    with pytest.raises(ValidationError, match="frozen_instance"):
        example.count = 2  # type: ignore[misc]
