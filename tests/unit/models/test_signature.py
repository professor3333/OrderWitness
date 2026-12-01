import json
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.models import FailureSignature, Phase

BASE: dict[str, Any] = {
    "phase": "call",
    "exception_type": "builtins.AssertionError",
    "location": "test/test_prase_it.py:765",
}


def make(**overrides: Any) -> FailureSignature:
    return FailureSignature.model_validate_json(json.dumps(BASE | overrides))


def test_matching_ignores_the_message_fingerprint() -> None:
    a = make(message_fingerprint="a" * 64)
    b = make(message_fingerprint="b" * 64)
    assert a.matches(b)
    assert a.signature_id == b.signature_id


@pytest.mark.parametrize(
    "override",
    [
        {"phase": "setup"},
        {"exception_type": "builtins.KeyError"},
        {"location": "test/test_prase_it.py:774"},
        {"location": "test/other.py:765"},
    ],
)
def test_any_match_field_change_breaks_the_match(override: dict[str, str]) -> None:
    assert not make().matches(make(**override))
    assert make().signature_id != make(**override).signature_id


def test_signature_id_is_stable_and_short() -> None:
    signature = make()
    assert signature.signature_id == make().signature_id
    assert len(signature.signature_id) == 12
    assert int(signature.signature_id, 16) >= 0
    assert signature.match_key == (
        Phase.CALL,
        "builtins.AssertionError",
        "test/test_prase_it.py:765",
    )


@pytest.mark.parametrize(
    "exception_type",
    ["AssertionError", "builtins.AssertionError", "tests.test_x.test_f.<locals>.MyError"],
)
def test_accepts_dotted_exception_names(exception_type: str) -> None:
    assert make(exception_type=exception_type).exception_type == exception_type


@pytest.mark.parametrize("exception_type", ["", "1Error", "a..b", "a b", "x" * 201])
def test_rejects_malformed_exception_names(exception_type: str) -> None:
    with pytest.raises(ValidationError, match="exception_type"):
        make(exception_type=exception_type)


@pytest.mark.parametrize(
    "location",
    [
        "/abs/path/test_x.py:3",
        "../outside/test_x.py:3",
        "tests/../../x.py:3",
        "tests/test_x.py",
        "tests/test_x.py:0",
        "tests/test_x.py:-1",
        "tests/test_x.py:abc",
        ":3",
        "C:\\tests\\test_x.py:3",
        "tests/a:b.py:3",
    ],
)
def test_rejects_non_relative_or_malformed_locations(location: str) -> None:
    with pytest.raises(ValidationError, match="location"):
        make(location=location)


@pytest.mark.parametrize("fingerprint", ["A" * 64, "a" * 63, "g" * 64, ""])
def test_rejects_malformed_fingerprints(fingerprint: str) -> None:
    with pytest.raises(ValidationError, match="message_fingerprint"):
        make(message_fingerprint=fingerprint)
