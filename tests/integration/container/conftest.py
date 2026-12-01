from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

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
    """Build the generic guest image once. CI sets OW_REQUIRE_CONTAINER=1 so this never skips."""
    if not _engine_available():
        if os.environ.get("OW_REQUIRE_CONTAINER") == "1":
            pytest.fail("a container engine is required but not available")
        pytest.skip("no container engine available")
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


@pytest.fixture
def container_runner(guest_image: str) -> ContainerRunner:
    return ContainerRunner(image=guest_image)


def leftover_containers() -> list[str]:
    listed = subprocess.run(
        [DOCKER, "ps", "--all", "--quiet", f"--filter=label={RUN_LABEL}"],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return listed.stdout.split()
