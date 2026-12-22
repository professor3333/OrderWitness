"""A project's own serial run, recorded as its CI would, becomes an incident that confirms."""

import os
import subprocess
from pathlib import Path

from orderwitness.intake.capture import CaptureCode, capture_incident
from orderwitness.models.incident import Provenance
from orderwitness.probe.confirm import confirm_incident
from orderwitness.recorder import GUEST_PLUGIN_DIR, PLUGIN_MODULE
from orderwitness.sandbox import LocalRunner
from tests.conftest import GuestInterpreter
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION


def record_the_whole_suite(guest: GuestInterpreter, project: Path, events: Path) -> int:
    """Run every test in pytest's own order with the recorder, as a project's CI job would."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "OW_"))}
    env |= {"PYTHONPATH": str(GUEST_PLUGIN_DIR), "PYTHONDONTWRITEBYTECODE": "1"}
    env["PYTHONHASHSEED"] = "0"
    command = [
        str(guest.python),
        "-m",
        "pytest",
        "-p",
        PLUGIN_MODULE,
        "-p",
        "no:cacheprovider",
        f"--rootdir={project}",
        f"--ow-events={events}",
    ]
    done = subprocess.run(command, cwd=project, env=env, capture_output=True, timeout=60)
    return done.returncode


def test_a_recorded_red_run_becomes_an_incident_that_confirms(
    guest: GuestInterpreter, runner: LocalRunner, env_polluter: Path, tmp_path: Path
) -> None:
    events = tmp_path / "events.jsonl"
    assert record_the_whole_suite(guest, env_polluter, events) == 1

    got = capture_incident(
        events.read_bytes(),
        repository="https://example.invalid/fixtures/env_polluter",
        revision="0" * 40,
    )

    assert got.code is CaptureCode.CAPTURED, got.reason
    incident = got.incident
    assert incident is not None
    assert incident.order == (POLLUTER, UNRELATED, VICTIM)
    assert incident.signature.location == VICTIM_LOCATION
    assert incident.provenance is Provenance.CAPTURED
    assert incident.runner.python_version == guest.python_version
    assert incident.runner.pytest_version == guest.pytest_version
    assert incident.runner.hash_seed == "0"
    report = confirm_incident(runner, env_polluter, incident, seed=301)
    assert report.confirmed
