import pytest
from pydantic import ValidationError

from orderwitness.models import PLACEBO, StateHandle


@pytest.mark.parametrize("name", ["TEST_ENV", "test_env", "_INTERNAL_FLAG", "FEATURE2"])
def test_parses_environment_handles(name: str) -> None:
    handle = StateHandle.parse(f"env:{name}")
    assert (handle.kind, handle.name) == ("env", name)
    assert str(handle) == f"env:{name}"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("TEST_ENV", "env:NAME"),
        ("file:/etc/passwd", "env:NAME"),
        ("env:", "identifier"),
        ("env:BAD-NAME", "identifier"),
        ("env:1ST", "identifier"),
        ("env:GITHUB_TOKEN", "credential"),
        ("env:db_password", "credential"),
        ("env:api_key", "credential"),
        ("env:OW_SHAM_PLACEBO", "reserved for the sham"),
    ],
)
def test_rejects_malformed_secret_or_reserved_handles(text: str, message: str) -> None:
    with pytest.raises((ValueError, ValidationError), match=message):
        StateHandle.parse(text)


def test_placebo_is_a_valid_handle_for_internal_use() -> None:
    assert str(PLACEBO) == "env:OW_SHAM_PLACEBO"
