from pathlib import Path

import pytest

from orderwitness.models import FailureSignature, Phase, ProbeResult
from orderwitness.probe.classify import InvalidReason
from orderwitness.probe.witness import Recipe, WitnessReport, check_order_witness
from orderwitness.sandbox import LocalRunner
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION

TARGET = FailureSignature(
    phase=Phase.CALL, exception_type="builtins.AssertionError", location=VICTIM_LOCATION
)


def check(
    runner: LocalRunner, project: Path, polluter: str, trials_per_arm: int = 3
) -> WitnessReport:
    return check_order_witness(
        runner, project, polluter, VICTIM, TARGET, seed=301, trials_per_arm=trials_per_arm
    )


def test_real_polluter_is_an_established_order_witness(
    runner: LocalRunner, env_polluter: Path
) -> None:
    report = check(runner, env_polluter, POLLUTER)
    assert report.established
    assert report.results(Recipe.ALONE) == (ProbeResult.PASS,) * 3
    assert report.results(Recipe.PAIR) == (ProbeResult.TARGET_FAIL,) * 3
    pair_orders = {t.actual_order for t in report.trials if t.recipe is Recipe.PAIR}
    assert pair_orders == {(POLLUTER, VICTIM)}


def test_a_harmless_predecessor_is_not_a_witness(runner: LocalRunner, env_polluter: Path) -> None:
    report = check(runner, env_polluter, UNRELATED)
    assert not report.established
    assert report.results(Recipe.PAIR) == (ProbeResult.PASS,) * 3


def test_a_failure_elsewhere_does_not_match_the_target(
    runner: LocalRunner, env_polluter: Path
) -> None:
    wrong = TARGET.model_copy(update={"location": "test_settings.py:15"})
    report = check_order_witness(runner, env_polluter, POLLUTER, VICTIM, wrong, seed=301)
    assert not report.established
    assert report.results(Recipe.PAIR) == (ProbeResult.OTHER_FAIL,) * 3


def test_a_missing_polluter_makes_every_pair_trial_invalid(
    runner: LocalRunner, env_polluter: Path
) -> None:
    report = check(runner, env_polluter, "test_settings.py::test_removed")
    assert not report.established
    pair = [t for t in report.trials if t.recipe is Recipe.PAIR]
    assert {t.observation.reason for t in pair} == {InvalidReason.DRIFT}


def test_schedule_is_shuffled_reproducibly_by_seed(runner: LocalRunner, env_polluter: Path) -> None:
    first = [t.recipe for t in check(runner, env_polluter, POLLUTER).trials]
    again = [t.recipe for t in check(runner, env_polluter, POLLUTER).trials]
    assert first == again
    assert sorted(first) == [Recipe.ALONE] * 3 + [Recipe.PAIR] * 3


def test_report_round_trips_through_json(runner: LocalRunner, env_polluter: Path) -> None:
    report = check(runner, env_polluter, POLLUTER, trials_per_arm=1)
    restored = WitnessReport.model_validate_json(report.model_dump_json())
    assert restored == report
    assert restored.established


def test_polluter_and_victim_must_differ(runner: LocalRunner, env_polluter: Path) -> None:
    with pytest.raises(ValueError, match="different"):
        check(runner, env_polluter, VICTIM)
