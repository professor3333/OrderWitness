from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

import orderwitness.bundle.replay
import orderwitness.cli
import orderwitness.curation.cli
import orderwitness.doctor
import orderwitness.verifier.service
from orderwitness.sandbox import ContainerRunner
from orderwitness.sandbox.container import RUN_LABEL

REPO = Path(__file__).resolve().parents[3]
GUEST_IMAGE = "orderwitness-guest:py312-pytest9.2"
DOCKER = shutil.which("docker") or "docker"


def _engine_available() -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run([DOCKER, "info"], capture_output=True, timeout=60).returncode == 0


@pytest.fixture(scope="session")
def guest_image() -> str:
    """Build the generic guest image once. CI sets OW_REQUIRE_CONTAINER=1 so this never skips.

    A sealed VM cannot build, so OW_GUEST_IMAGE names an image its engine was given (ADR 0056).
    """
    if not _engine_available():
        if os.environ.get("OW_REQUIRE_CONTAINER") == "1":
            pytest.fail("a container engine is required but not available")
        pytest.skip("no container engine available")
    if prebuilt := os.environ.get("OW_GUEST_IMAGE"):
        return prebuilt
    build = subprocess.run(
        [
            DOCKER,
            "build",
            "--quiet",
            f"--file={REPO / 'images' / 'guest' / 'Containerfile'}",
            "--build-arg=LOCK=py312-pytest9.2.txt",
            f"--tag={GUEST_IMAGE}",
            str(REPO / "tests" / "guests"),
        ],
        capture_output=True,
        text=True,
        timeout=900,
    )
    if build.returncode != 0:
        pytest.fail(f"guest image build failed:\n{build.stderr[-4000:]}")
    return GUEST_IMAGE


TEST_TRIAL_LIMIT_S = 60.0
"""The trial limit in these tests, which are about outcomes and verdicts, not speed.

A busy hosted runner once started a container slowly enough that a trial passed the product's
15 s limit, and the verifier rightly withheld the mechanism (#93). The tests of the limit itself
build runners with their own limits.
"""


@dataclass(frozen=True)
class PatientContainerRunner(ContainerRunner):
    timeout_s: float = TEST_TRIAL_LIMIT_S


RUNNER_BUILDERS = (
    orderwitness.cli,
    orderwitness.doctor,
    orderwitness.verifier.service,
    orderwitness.bundle.replay,
    orderwitness.curation.cli,
)
"""The product modules that build container runners."""


@pytest.fixture(autouse=True)
def patient_container_runners(monkeypatch: pytest.MonkeyPatch) -> None:
    """Runners that the commands under test build get the test limit too.

    ``ow-curate draft`` and ``control`` set their runner's limit from their own ``--timeout``,
    whose default would otherwise put the product's 15 s back.
    """
    for module in RUNNER_BUILDERS:
        monkeypatch.setattr(module, "ContainerRunner", PatientContainerRunner)
    monkeypatch.setattr(orderwitness.curation.cli, "DEFAULT_TIMEOUT_S", TEST_TRIAL_LIMIT_S)


@pytest.fixture
def container_runner(guest_image: str) -> ContainerRunner:
    return PatientContainerRunner(image=guest_image)


def leftover_containers() -> list[str]:
    listed = subprocess.run(
        [DOCKER, "ps", "--all", "--quiet", f"--filter=label={RUN_LABEL}"],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return listed.stdout.split()
