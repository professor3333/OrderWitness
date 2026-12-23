"""``ow doctor`` on a real engine: the canary sees the boundary from inside a guest (ADR 0048)."""

from pathlib import Path

import pytest

from orderwitness import doctor
from orderwitness.cli import main
from orderwitness.sandbox import seccomp
from tests.integration.container.conftest import DOCKER, REPO

pytestmark = pytest.mark.container

ENGINE_DEFAULT = REPO / "images" / "seccomp" / "moby-default-docker-v29.8.2.json"


def boundary_in(found: doctor.Diagnosis, image: str) -> doctor.Check:
    (check,) = [c for c in found.checks if c.name == f"boundary in {image}"]
    return check


def test_the_canary_reports_every_item_as_the_runner_sets_it(guest_image: str) -> None:
    check = boundary_in(doctor.diagnose(docker=DOCKER, images=[guest_image]), guest_image)
    assert check.outcome is doctor.Outcome.OK, check.detail
    assert check.detail.startswith("Python 3.12.")


def test_under_the_engines_default_profile_the_canary_fails(
    guest_image: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seccomp, "PROFILE", ENGINE_DEFAULT)
    check = doctor.boundary(guest_image, doctor.run_canary(DOCKER))
    assert check.outcome is doctor.Outcome.FAIL
    assert check.detail == "process_vm_readv is 'read', not 'EPERM'"


def test_ow_doctor_passes_on_this_engine(
    guest_image: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "doctor.json"
    assert main(["doctor", "--docker", DOCKER, "--image", guest_image, "--json", str(out)]) == 0
    found = doctor.Diagnosis.model_validate_json(out.read_text(encoding="utf-8"))
    assert boundary_in(found, guest_image).outcome is doctor.Outcome.OK
    assert capsys.readouterr().out.splitlines()[-1].startswith("ow ")
