from pathlib import Path

import pytest

from orderwitness.cli import main as ow
from orderwitness.curation.cli import main as curate
from orderwitness.models.incident import IncidentManifest
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION


def test_draft_then_confirm_inside_containers(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = tmp_path / "incident.json"
    args = [
        "draft",
        f"--project={env_polluter}",
        f"--container={guest_image}",
        "--repository=https://example.invalid/fixtures/env_polluter",
        f"--revision={'0' * 40}",
        "--python-version=3.12",
        "--pytest-version=9.2.0",
        f"--polluter={POLLUTER}",
        f"--victim={VICTIM}",
        f"--out={incident}",
    ]
    assert curate(args) == 0
    assert "draft: DRAFTED" in capsys.readouterr().out
    manifest = IncidentManifest.model_validate_json(incident.read_text())
    assert manifest.signature.location == VICTIM_LOCATION
    assert set(manifest.order) == {POLLUTER, UNRELATED, VICTIM}
    confirm = ["confirm", f"--project={env_polluter}", f"--incident={incident}"]
    assert ow([*confirm, f"--container={guest_image}"]) == 0
    assert "incident: CONFIRMED" in capsys.readouterr().out


def test_a_pair_that_does_not_fail_is_reported_not_drafted(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = tmp_path / "incident.json"
    args = [
        "draft",
        f"--project={env_polluter}",
        f"--container={guest_image}",
        "--repository=https://example.invalid/fixtures/env_polluter",
        f"--revision={'0' * 40}",
        "--python-version=3.12",
        "--pytest-version=9.2.0",
        f"--polluter={UNRELATED}",
        f"--victim={VICTIM}",
        f"--out={incident}",
    ]
    assert curate(args) == 1
    assert "draft: PAIR PASSES" in capsys.readouterr().out
    assert not incident.exists()
