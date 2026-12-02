"""Example manifests are documentation; keep them valid against the real schema and fixture."""

from pathlib import Path

import pytest

from orderwitness.models import IncidentManifest

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = sorted((REPO / "examples").glob("*.incident.json"))


def test_there_is_at_least_one_example() -> None:
    assert EXAMPLES


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_example_manifest_is_valid(path: Path) -> None:
    IncidentManifest.model_validate_json(path.read_bytes())


def test_env_polluter_example_names_real_fixture_tests() -> None:
    manifest = IncidentManifest.model_validate_json(
        (REPO / "examples" / "env_polluter.incident.json").read_bytes()
    )
    source = (REPO / "tests/fixtures/projects/env_polluter/test_settings.py").read_text()
    for nodeid in manifest.order:
        assert f"def {nodeid.split('::')[-1]}(" in source
