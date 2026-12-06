import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from orderwitness.models.incident import IncidentManifest, RunnerConfig, Workspace

REPO = Path(__file__).resolve().parents[3]


def test_the_default_workspace_is_read_only_and_never_serialized() -> None:
    config = RunnerConfig(python_version="3.8", pytest_version="7.0.1")
    assert config.workspace is Workspace.READ_ONLY
    assert "workspace" not in config.model_dump(mode="json")
    assert "workspace" not in json.loads(config.model_dump_json())


@pytest.mark.parametrize(
    "path", sorted((REPO / "benchmark" / "public").glob("*.json")), ids=lambda p: p.stem
)
def test_published_incidents_keep_their_serialization(path: Path) -> None:
    """Only scratch-copy incidents carry the key, so older candidates' digests stay valid."""
    manifest = IncidentManifest.model_validate_json(path.read_text())
    original = json.loads(path.read_text())["runner"]
    serialized = manifest.model_dump(mode="json")["runner"]
    assert ("workspace" in serialized) is (manifest.runner.workspace is Workspace.SCRATCH_COPY)
    assert serialized.get("workspace") == original.get("workspace")
    reparsed = IncidentManifest.model_validate_json(manifest.model_dump_json())
    assert reparsed.digest() == manifest.digest()


def test_a_scratch_copy_is_serialized_and_round_trips() -> None:
    config = RunnerConfig(
        python_version="3.8", pytest_version="7.0.1", workspace=Workspace.SCRATCH_COPY
    )
    data = json.loads(config.model_dump_json())
    assert data["workspace"] == "scratch_copy"
    assert RunnerConfig.model_validate_json(config.model_dump_json()) == config


def test_unknown_workspaces_are_refused() -> None:
    with pytest.raises(ValidationError):
        RunnerConfig.model_validate_json(
            '{"python_version": "3.8", "pytest_version": "7.0.1", "workspace": "writable"}'
        )
