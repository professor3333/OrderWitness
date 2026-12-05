import copy
import json
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.models.candidate import Candidate

P = "t.py::test_polluter"
V = "t.py::test_victim"


def data() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "incident": {
            "schema_version": 1,
            "repository": "https://example.invalid/owner/project",
            "revision": "a" * 40,
            "runner": {"python_version": "3.8", "pytest_version": "6.2.5"},
            "order": ["t.py::test_other", P, V],
            "victim": V,
            "signature": {
                "phase": "call",
                "exception_type": "builtins.AssertionError",
                "location": "t.py:9",
            },
        },
        "polluter": P,
        "handle": {"kind": "env", "name": "FEATURE_FLAG"},
        "project_tree": "b" * 64,
        "image": "sha256:" + "c" * 64,
    }


def parse(value: dict[str, Any]) -> Candidate:
    return Candidate.model_validate_json(json.dumps(value))


def test_valid_candidate_parses_and_has_a_stable_digest() -> None:
    candidate = parse(data())
    assert candidate.incident.victim == V
    assert len(candidate.digest()) == 64
    assert candidate.digest() == parse(dict(reversed(list(data().items())))).digest()


def test_digest_changes_with_any_part_of_the_claim() -> None:
    changed = copy.deepcopy(data())
    changed["handle"]["name"] = "OTHER_FLAG"
    assert parse(data()).digest() != parse(changed).digest()


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("polluter",), V, "predecessor"),
        (("polluter",), "t.py::test_absent", "predecessor"),
        (("handle", "name"), "OW_SHAM_PLACEBO", "placebo"),
        (("handle", "name"), "API_TOKEN", "credential"),
        (("project_tree",), "B" * 64, "SHA-256"),
        (("image",), "orderwitness-guest:latest", "sha256"),
        (("schema_version",), 2, "literal"),
    ],
)
def test_rejects_invalid_claims(path: tuple[str, ...], value: Any, message: str) -> None:
    broken = copy.deepcopy(data())
    target = broken
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValidationError, match=message):
        parse(broken)
