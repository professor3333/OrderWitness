import json
from pathlib import Path
from typing import Any

import pytest

from orderwitness.models import IncidentManifest, ProbeResult
from orderwitness.probe.confirm import ConfirmationReport, confirm_incident
from orderwitness.probe.witness import Recipe, recipe_order
from orderwitness.sandbox import LocalRunner
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION


def manifest(order: list[str]) -> IncidentManifest:
    data: dict[str, Any] = {
        "schema_version": 1,
        "repository": "https://example.invalid/fixtures/env_polluter",
        "revision": "0" * 40,
        "runner": {"python_version": "3.12", "pytest_version": "9.2.0", "hash_seed": "0"},
        "order": order,
        "victim": VICTIM,
        "signature": {
            "phase": "call",
            "exception_type": "builtins.AssertionError",
            "location": VICTIM_LOCATION,
        },
    }
    return IncidentManifest.model_validate_json(json.dumps(data))


def test_captured_order_with_the_polluter_is_confirmed(
    runner: LocalRunner, env_polluter: Path
) -> None:
    incident = manifest([POLLUTER, UNRELATED, VICTIM])
    report = confirm_incident(runner, env_polluter, incident, seed=301)
    assert report.confirmed
    assert report.results(Recipe.ALONE) == (ProbeResult.PASS,) * 3
    assert report.results(Recipe.PREFIX) == (ProbeResult.TARGET_FAIL,) * 3
    assert report.incident_digest == incident.digest()
    prefix_orders = {t.actual_order for t in report.trials if t.recipe is Recipe.PREFIX}
    assert prefix_orders == {(POLLUTER, UNRELATED, VICTIM)}


def test_an_order_that_does_not_fail_is_not_confirmed(
    runner: LocalRunner, env_polluter: Path
) -> None:
    report = confirm_incident(runner, env_polluter, manifest([UNRELATED, VICTIM]), seed=301)
    assert not report.confirmed
    assert report.results(Recipe.PREFIX) == (ProbeResult.PASS,) * 3


def test_report_round_trips_through_json(runner: LocalRunner, env_polluter: Path) -> None:
    report = confirm_incident(
        runner, env_polluter, manifest([POLLUTER, VICTIM]), seed=7, trials_per_arm=1
    )
    assert ConfirmationReport.model_validate_json(report.model_dump_json()) == report


def test_two_test_recipes_cannot_stand_in_for_a_prefix() -> None:
    with pytest.raises(ValueError, match="not a plain two-test replay"):
        recipe_order(Recipe.PREFIX, POLLUTER, VICTIM)
