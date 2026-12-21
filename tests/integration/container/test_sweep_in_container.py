"""The sweep reads the real engine's labelled containers and removes a left-over one by name."""

import subprocess
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from orderwitness.sandbox.container import RUN_LABEL
from orderwitness.sandbox.sweep import labelled, left_over, remove
from tests.integration.container.conftest import DOCKER

pytestmark = pytest.mark.container


def test_a_container_left_by_a_killed_run_is_found_and_removed(guest_image: str) -> None:
    # Created and never started, as a run killed during creation leaves it. Only this
    # container is ever removed here: others may belong to a run that is still going.
    name = f"ow-run-sweep-{uuid.uuid4().hex[:12]}"
    create = [DOCKER, "create", f"--name={name}", f"--label={RUN_LABEL}=1", "--network=none"]
    subprocess.run(
        [*create, guest_image, "true"],
        capture_output=True,
        timeout=60,
        check=True,
    )
    try:
        found = {container.name: container for container in labelled(DOCKER)}
        mine = found[name]
        assert mine.state == "created"
        assert abs(datetime.now(UTC) - mine.created) < timedelta(minutes=5)
        assert mine not in left_over([mine], datetime.now(UTC))
        assert mine in left_over([mine], datetime.now(UTC) + timedelta(hours=2))
        assert remove(mine, DOCKER)
        assert name not in {container.name for container in labelled(DOCKER)}
    finally:
        subprocess.run(
            [DOCKER, "rm", "--force", name], capture_output=True, timeout=60, check=False
        )
