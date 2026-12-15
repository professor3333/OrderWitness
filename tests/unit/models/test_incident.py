import copy
import json
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.models import IncidentManifest

P = "test/test_prase_it.py::BaseTests::test_envvar_defined_false_upper_case"
V = "test/test_prase_it.py::BaseTests::test_envvar_defined_false"
UNRELATED = "test/test_prase_it.py::BaseTests::test_read_configuration_variable"


def manifest_data() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "repository": "https://github.com/naorlivne/parse_it",
        "revision": "886d7de0e74e67edc136411a5220e35c1149e743",
        "runner": {"python_version": "3.8", "pytest_version": "6.2.5", "hash_seed": "0"},
        "order": [UNRELATED, P, V],
        "victim": V,
        "signature": {
            "phase": "call",
            "exception_type": "builtins.AssertionError",
            "location": "test/test_prase_it.py:765",
        },
    }


def parse(data: dict[str, Any]) -> IncidentManifest:
    return IncidentManifest.model_validate_json(json.dumps(data))


def test_valid_manifest_parses() -> None:
    manifest = parse(manifest_data())
    assert manifest.victim == V
    assert manifest.predecessors == (UNRELATED, P)
    assert manifest.runner.disabled_plugins == ()
    assert manifest.image_digest is None


def test_order_must_end_with_the_victim() -> None:
    data = manifest_data()
    data["order"] = [P, V, UNRELATED]
    with pytest.raises(ValidationError, match="order must end with the victim"):
        parse(data)


def test_order_needs_a_predecessor() -> None:
    data = manifest_data()
    data["order"] = [V]
    with pytest.raises(ValidationError, match="too_short"):
        parse(data)


def test_order_rejects_duplicates() -> None:
    data = manifest_data()
    data["order"] = [P, P, V]
    with pytest.raises(ValidationError, match="duplicate"):
        parse(data)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("revision",), "886d7de"),
        (("revision",), "886D7DE0E74E67EDC136411A5220E35C1149E743"),
        (("image_digest",), "sha256:abc"),
        (("repository",), "http://github.com/a/b"),
        (("repository",), "https://github.com/a"),
        (("runner", "python_version"), "three"),
        (("runner", "hash_seed"), "4294967296"),
        (("runner", "disabled_plugins"), ["-p evil"]),
        (("schema_version",), 2),
        (("victim",), " padded"),
        (("victim",), "-k expression"),
        (("victim",), "tests/test_x.py::t\nsecond"),
    ],
)
def test_rejects_invalid_fields(path: tuple[str, ...], value: object) -> None:
    data = manifest_data()
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        parse(data)


def test_rejects_unknown_fields_at_any_level() -> None:
    data = manifest_data()
    data["runner"]["extra_args"] = ["-p", "something"]
    with pytest.raises(ValidationError, match="extra_forbidden"):
        parse(data)


def test_digest_is_independent_of_key_order() -> None:
    data = manifest_data()
    reordered = dict(reversed(list(copy.deepcopy(data).items())))
    assert parse(data).digest() == parse(reordered).digest()
    assert len(parse(data).digest()) == 64


def test_digest_changes_with_the_order() -> None:
    data = manifest_data()
    changed = copy.deepcopy(data)
    changed["order"] = [P, UNRELATED, V]
    assert parse(data).digest() != parse(changed).digest()


def test_provenance_is_optional_and_validated() -> None:
    assert parse(manifest_data()).provenance is None
    assert parse(manifest_data() | {"provenance": "reconstructed"}).provenance == "reconstructed"
    with pytest.raises(ValidationError):
        parse(manifest_data() | {"provenance": "guessed"})


def test_project_environment_is_declared_on_the_runner() -> None:
    data = manifest_data()
    data["runner"]["environment"] = {"TEST_FILES_LOCATION": "test/test_files"}
    assert parse(data).runner.environment == {"TEST_FILES_LOCATION": "test/test_files"}
    assert parse(manifest_data()).runner.environment == {}


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("GH_TOKEN", "x", "credential"),
        ("AWS_SECRET_ACCESS_KEY", "x", "credential"),
        ("DB_PASSWORD", "x", "credential"),
        ("DB_PASS", "x", "credential"),
        ("SMTP_PWD", "x", "credential"),
        ("PYTEST_ADDOPTS", "-p evil", "reserved"),
        ("PYTHONPATH", "/opt/evil", "reserved"),
        ("LD_PRELOAD", "/opt/evil.so", "reserved"),
        ("OW_ANYTHING", "x", "reserved"),
        ("LC_ALL", "C", "reserved"),
        ("PATH", "/bin", "reserved"),
        ("lowercase", "x", "uppercase identifier"),
        ("WITH-DASH", "x", "uppercase identifier"),
        ("MULTI", "line\nvalue", "single line"),
        ("LONG", "x" * 1025, "too long"),
    ],
)
def test_project_environment_rejects_secret_reserved_and_malformed_entries(
    name: str, value: str, message: str
) -> None:
    data = manifest_data()
    data["runner"]["environment"] = {name: value}
    with pytest.raises(ValidationError, match=message):
        parse(data)


def test_project_environment_size_is_capped() -> None:
    data = manifest_data()
    data["runner"]["environment"] = {f"VAR_{i}": "x" for i in range(33)}
    with pytest.raises(ValidationError, match="at most 32"):
        parse(data)
