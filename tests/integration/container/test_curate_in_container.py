from pathlib import Path

import pytest

from orderwitness.cli import main as ow
from orderwitness.curation.cli import main as curate
from orderwitness.curation.controls import ControlReport
from orderwitness.models.incident import IncidentManifest, Workspace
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


SCRATCH_PAIR = """import os
from pathlib import Path


def test_polluter():
    os.environ["OW_SCRATCH_MODE"] = "on"


def test_other():
    pass


def test_victim():
    Path("victim-output.txt").write_text("written")
    assert "OW_SCRATCH_MODE" not in os.environ
"""


def test_a_victim_that_writes_needs_and_records_a_scratch_copy(
    guest_image: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = tmp_path / "scratch-pair"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "test_scratch.py").write_text(SCRATCH_PAIR)
    incident = tmp_path / "incident.json"
    args = [
        "draft",
        f"--project={project}",
        f"--container={guest_image}",
        "--repository=https://example.invalid/fixtures/scratch-pair",
        f"--revision={'0' * 40}",
        "--python-version=3.12",
        "--pytest-version=9.2.0",
        "--polluter=test_scratch.py::test_polluter",
        "--victim=test_scratch.py::test_victim",
        f"--out={incident}",
    ]
    assert curate(args) == 1
    assert "draft: VICTIM FAILS ALONE" in capsys.readouterr().out
    assert curate([*args, "--scratch-copy"]) == 0
    capsys.readouterr()
    manifest = IncidentManifest.model_validate_json(incident.read_text())
    assert manifest.runner.workspace is Workspace.SCRATCH_COPY
    confirm = ["confirm", f"--project={project}", f"--incident={incident}"]
    assert ow([*confirm, f"--container={guest_image}"]) == 0
    assert "incident: CONFIRMED" in capsys.readouterr().out
    assert not (project / "victim-output.txt").exists()


def test_a_control_is_kept_only_when_its_replays_agree_with_its_kind(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    replays = tmp_path / "replays.json"
    args = [
        "control",
        f"--project={env_polluter}",
        f"--container={guest_image}",
        "--repository=https://example.invalid/fixtures/env_polluter",
        f"--revision={'0' * 40}",
        "--python-version=3.12",
        "--pytest-version=9.2.0",
        f"--polluter={POLLUTER}",
        f"--victim={VICTIM}",
        f"--out={tmp_path / 'control.json'}",
        f"--json={replays}",
    ]
    assert curate([*args, "--kind=other_signature"]) == 0
    assert "control (other signature): QUALIFIED" in capsys.readouterr().out
    assert ControlReport.model_validate_json(replays.read_text()).qualified
    assert curate([*args, "--kind=order_passes"]) == 1
    assert "control (order passes): NOT QUALIFIED" in capsys.readouterr().out
    assert not ControlReport.model_validate_json(replays.read_text()).qualified
