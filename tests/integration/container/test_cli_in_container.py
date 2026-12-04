import json
from pathlib import Path

import pytest

from orderwitness.cli import main
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION

pytestmark = pytest.mark.container


def test_collect_inside_a_container(
    guest_image: str, env_polluter: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["collect", f"--project={env_polluter}", f"--container={guest_image}"]) == 0
    assert capsys.readouterr().out.splitlines() == [POLLUTER, UNRELATED, VICTIM]


def test_confirm_inside_containers(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = tmp_path / "incident.json"
    incident.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repository": "https://example.invalid/fixtures/env_polluter",
                "revision": "0" * 40,
                "runner": {"python_version": "3.12", "pytest_version": "9.2.0"},
                "order": [POLLUTER, UNRELATED, VICTIM],
                "victim": VICTIM,
                "signature": {
                    "phase": "call",
                    "exception_type": "builtins.AssertionError",
                    "location": VICTIM_LOCATION,
                },
            }
        )
    )
    args = [f"--project={env_polluter}", f"--container={guest_image}", f"--incident={incident}"]
    assert main(["confirm", *args]) == 0
    out = capsys.readouterr().out
    assert "incident: CONFIRMED" in out
    assert "runner: container sha256:" in out


def test_verify_inside_containers(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = tmp_path / "incident.json"
    incident.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repository": "https://example.invalid/fixtures/env_polluter",
                "revision": "0" * 40,
                "runner": {"python_version": "3.12", "pytest_version": "9.2.0"},
                "order": [POLLUTER, UNRELATED, VICTIM],
                "victim": VICTIM,
                "signature": {
                    "phase": "call",
                    "exception_type": "builtins.AssertionError",
                    "location": VICTIM_LOCATION,
                },
            }
        )
    )
    args = [
        f"--project={env_polluter}",
        f"--container={guest_image}",
        f"--incident={incident}",
        f"--polluter={POLLUTER}",
        "--handle=env:OW_FEATURE_FLAG",
    ]
    assert main(["verify", *args]) == 0
    assert "verdict: MECHANISM SUPPORTED" in capsys.readouterr().out


def test_search_inside_containers(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = tmp_path / "incident.json"
    incident.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repository": "https://example.invalid/fixtures/env_polluter",
                "revision": "0" * 40,
                "runner": {"python_version": "3.12", "pytest_version": "9.2.0"},
                "order": [UNRELATED, POLLUTER, VICTIM],
                "victim": VICTIM,
                "signature": {
                    "phase": "call",
                    "exception_type": "builtins.AssertionError",
                    "location": VICTIM_LOCATION,
                },
            }
        )
    )
    args = [f"--project={env_polluter}", f"--container={guest_image}", f"--incident={incident}"]
    assert main(["search", *args]) == 0
    assert f"  polluter: {POLLUTER}" in capsys.readouterr().out
