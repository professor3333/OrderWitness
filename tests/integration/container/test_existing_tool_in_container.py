"""detect-test-pollution, inside the same container boundary as a replay (ADR 0025)."""

import importlib.util
import json
from pathlib import Path

import pytest

from orderwitness.existing_tool import ToolOutcome, ToolPin, run_tool
from orderwitness.models.incident import IncidentManifest
from orderwitness.sandbox import ContainerRunner
from tests.integration.container.conftest import leftover_containers
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION

pytestmark = pytest.mark.container


def incident(*order: str) -> IncidentManifest:
    manifest = {
        "schema_version": 1,
        "repository": "https://example.invalid/fixtures/env_polluter",
        "revision": "0" * 40,
        "runner": {"python_version": "3.12", "pytest_version": "9.2.0", "hash_seed": "0"},
        "order": list(order),
        "victim": VICTIM,
        "signature": {
            "phase": "call",
            "exception_type": "builtins.AssertionError",
            "location": VICTIM_LOCATION,
        },
    }
    return IncidentManifest.model_validate_json(json.dumps(manifest))


def installed(pin: ToolPin) -> bytes:
    """The release the tests install, which is the pinned 1.2.0, read without importing it."""
    spec = importlib.util.find_spec("detect_test_pollution")
    assert spec is not None
    assert spec.origin is not None
    return Path(spec.origin).read_bytes()


def test_the_tool_names_the_polluter_from_the_captured_order(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    order = incident(POLLUTER, UNRELATED, VICTIM)
    report = run_tool(container_runner, env_polluter, order, installed, time_limit_s=120)
    assert (report.outcome, report.polluter, report.pytest_runs) == (
        ToolOutcome.FOUND,
        POLLUTER,
        4,
    ), report.progress
    assert report.image is not None
    assert report.image.startswith("sha256:")
    assert not leftover_containers()


def test_the_tool_stops_when_the_order_does_not_fail_the_victim(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    order = incident(UNRELATED, VICTIM)
    report = run_tool(container_runner, env_polluter, order, installed, time_limit_s=120)
    assert (report.outcome, report.polluter, report.pytest_runs) == (
        ToolOutcome.ORDER_PASSES,
        None,
        2,
    ), report.progress
