import json
from typing import Any

import pytest

from orderwitness.models import FailureSignature, Phase
from tests.integration.recorder.conftest import RecordedRun, RunRecorded

PROJECT = {
    "helpers.py": """
        def check_absent(environ, key):
            assert key not in environ
    """,
    "conftest.py": """
        import pytest

        @pytest.fixture
        def broken_fixture():
            raise RuntimeError("fixture could not start")
    """,
    "test_sig.py": """
        import os
        import unittest

        from helpers import check_absent

        def test_direct_assert():
            assert os.environ.get("OW_SIG_VALUE") is None

        def test_fails_in_helper():
            check_absent({"K": 1}, "K")

        def test_fails_in_stdlib_assertion():
            unittest.TestCase().assertFalse("value")

        def test_fails_in_setup(broken_fixture):
            pass

        def test_local_exception_type():
            class LocalError(Exception):
                pass
            raise LocalError(repr(object()))

        def test_passes():
            pass
    """,
}


def signatures(run: RecordedRun) -> dict[str, dict[str, Any]]:
    return {
        e["nodeid"].split("::")[1]: e["signature"]
        for e in run.of_type("phase")
        if e["signature"] is not None
    }


@pytest.fixture
def run(run_recorded: RunRecorded, monkeypatch: pytest.MonkeyPatch) -> RecordedRun:
    monkeypatch.setenv("OW_SIG_VALUE", "polluted")
    return run_recorded(PROJECT)


def test_signatures_validate_against_the_controller_schema(run: RecordedRun) -> None:
    found = signatures(run)
    assert set(found) == {
        "test_direct_assert",
        "test_fails_in_helper",
        "test_fails_in_stdlib_assertion",
        "test_fails_in_setup",
        "test_local_exception_type",
    }
    for raw in found.values():
        FailureSignature.model_validate_json(json.dumps(raw))


def test_passing_phases_carry_no_signature(run: RecordedRun) -> None:
    passing = [e for e in run.of_type("phase") if e["outcome"] == "passed"]
    assert passing
    assert all(e["signature"] is None for e in passing)


@pytest.mark.parametrize(
    ("test", "phase", "exception_type", "location"),
    [
        ("test_direct_assert", "call", "builtins.AssertionError", "test_sig.py:8"),
        ("test_fails_in_helper", "call", "builtins.AssertionError", "helpers.py:3"),
        ("test_fails_in_stdlib_assertion", "call", "builtins.AssertionError", "test_sig.py:14"),
        ("test_fails_in_setup", "setup", "builtins.RuntimeError", "conftest.py:6"),
        (
            "test_local_exception_type",
            "call",
            "test_sig.test_local_exception_type.<locals>.LocalError",
            "test_sig.py:22",
        ),
    ],
)
def test_location_is_the_innermost_project_frame(
    run: RecordedRun, test: str, phase: str, exception_type: str, location: str
) -> None:
    signature = signatures(run)[test]
    assert signature["phase"] == phase
    assert signature["exception_type"] == exception_type
    assert signature["location"] == location


def test_polluting_value_changes_the_fingerprint_but_not_the_match(
    run_recorded: RunRecorded, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OW_SIG_VALUE", "first")
    first = FailureSignature.model_validate(
        signatures(run_recorded(PROJECT))["test_direct_assert"], strict=False
    )
    monkeypatch.setenv("OW_SIG_VALUE", "second")
    second = FailureSignature.model_validate(
        signatures(run_recorded(PROJECT))["test_direct_assert"], strict=False
    )
    assert first.matches(second)
    assert first.phase is Phase.CALL
    assert first.message_fingerprint != second.message_fingerprint


def test_memory_addresses_do_not_change_the_fingerprint(run_recorded: RunRecorded) -> None:
    # The message is repr(object()), which embeds a different address every run.
    first = signatures(run_recorded(PROJECT))["test_local_exception_type"]
    second = signatures(run_recorded(PROJECT))["test_local_exception_type"]
    assert first["message_fingerprint"] == second["message_fingerprint"]
