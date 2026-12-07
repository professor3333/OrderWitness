from pathlib import Path

import pytest

from orderwitness.models import PLACEBO, FailureSignature, Phase, ProbeResult, StateHandle, Verdict
from orderwitness.probe.classify import InvalidReason
from orderwitness.probe.mechanism import (
    EXPECTED,
    MechanismReport,
    mechanism_schedule,
    verify_mechanism,
)
from orderwitness.probe.witness import Recipe
from orderwitness.sandbox import LocalRunner
from tests.integration.projects import (
    ATTR_POLLUTER,
    ATTR_VICTIM,
    ATTR_VICTIM_LOCATION,
    POLLUTER,
    TWO_POLLUTER,
    TWO_VICTIM,
    TWO_VICTIM_LOCATION,
    UNRELATED,
    VICTIM,
    VICTIM_LOCATION,
)


def target(location: str) -> FailureSignature:
    return FailureSignature(
        phase=Phase.CALL, exception_type="builtins.AssertionError", location=location
    )


def verify(
    runner: LocalRunner,
    project: Path,
    polluter: str,
    victim: str,
    location: str,
    handle: str,
    trials: int = 3,
) -> MechanismReport:
    return verify_mechanism(
        runner,
        project,
        polluter,
        victim,
        target(location),
        StateHandle.parse(handle),
        seed=301,
        trials_per_arm=trials,
    )


def test_the_polluting_key_is_a_supported_mechanism(
    runner: LocalRunner, env_polluter: Path
) -> None:
    report = verify(runner, env_polluter, POLLUTER, VICTIM, VICTIM_LOCATION, "env:OW_FEATURE_FLAG")
    assert report.verdict is Verdict.MECHANISM_SUPPORTED
    assert report.results(Recipe.RESTORE) == (ProbeResult.PASS,) * 3
    assert report.results(Recipe.SHAM) == (ProbeResult.TARGET_FAIL,) * 3
    assert report.results(Recipe.TRANSFER) == (ProbeResult.TARGET_FAIL,) * 3
    changed = {t.recipe: t.intervention_changed for t in report.trials}
    assert changed[Recipe.RESTORE] is True
    assert changed[Recipe.SHAM] is False
    assert changed[Recipe.TRANSFER] is True


def test_an_unrelated_key_leaves_only_the_order_witness(
    runner: LocalRunner, env_polluter: Path
) -> None:
    report = verify(
        runner, env_polluter, POLLUTER, VICTIM, VICTIM_LOCATION, "env:OW_UNRELATED_SETTING"
    )
    assert report.verdict is Verdict.ORDER_WITNESS_ONLY
    assert report.order_witness
    assert report.results(Recipe.RESTORE) == (ProbeResult.TARGET_FAIL,) * 3
    assert report.results(Recipe.TRANSFER) == (ProbeResult.PASS,) * 3


def test_a_second_channel_makes_transfer_fail_even_though_restore_rescues(
    runner: LocalRunner, two_channels: Path
) -> None:
    report = verify(
        runner, two_channels, TWO_POLLUTER, TWO_VICTIM, TWO_VICTIM_LOCATION, "env:OW_MODE"
    )
    assert report.verdict is Verdict.ORDER_WITNESS_ONLY
    assert report.holds(Recipe.RESTORE)
    assert report.holds(Recipe.SHAM)
    assert report.results(Recipe.TRANSFER) == (ProbeResult.PASS,) * 3


def test_a_harmless_predecessor_is_inconclusive(runner: LocalRunner, env_polluter: Path) -> None:
    report = verify(
        runner, env_polluter, UNRELATED, VICTIM, VICTIM_LOCATION, "env:OW_FEATURE_FLAG", trials=1
    )
    assert report.verdict is Verdict.INCONCLUSIVE


def test_report_never_contains_a_captured_value(runner: LocalRunner, env_polluter: Path) -> None:
    report = verify(
        runner, env_polluter, POLLUTER, VICTIM, VICTIM_LOCATION, "env:OW_FEATURE_FLAG", trials=1
    )
    dumped = report.model_dump_json()
    assert '"on"' not in dumped
    assert MechanismReport.model_validate_json(dumped) == report


def test_schedule_covers_every_arm_reproducibly(runner: LocalRunner, env_polluter: Path) -> None:
    first = verify(
        runner, env_polluter, POLLUTER, VICTIM, VICTIM_LOCATION, "env:OW_FEATURE_FLAG", trials=1
    )
    again = verify(
        runner, env_polluter, POLLUTER, VICTIM, VICTIM_LOCATION, "env:OW_FEATURE_FLAG", trials=1
    )
    assert [t.recipe for t in first.trials] == [t.recipe for t in again.trials]
    assert sorted(t.recipe for t in first.trials) == sorted(
        Recipe(r) for r in ("alone", "pair", "restore", "sham", "transfer")
    )


def test_rejects_the_placebo_and_a_self_pair(runner: LocalRunner, env_polluter: Path) -> None:
    with pytest.raises(ValueError, match="placebo"):
        verify_mechanism(
            runner, env_polluter, POLLUTER, VICTIM, target(VICTIM_LOCATION), PLACEBO, seed=1
        )
    with pytest.raises(ValueError, match="different"):
        verify(runner, env_polluter, VICTIM, VICTIM, VICTIM_LOCATION, "env:OW_FEATURE_FLAG")


def test_the_schedule_is_a_pure_function_of_seed_and_trials() -> None:
    assert mechanism_schedule(301) == mechanism_schedule(301)
    assert mechanism_schedule(301) != mechanism_schedule(302)
    assert sorted(mechanism_schedule(301)) == sorted(r for r in EXPECTED for _ in range(3))
    with pytest.raises(ValueError, match="at least 1"):
        mechanism_schedule(301, 0)


# Attribute handles (ADR 0011): module state restored in place, so every bound name sees it.


def test_a_module_dict_bound_under_a_second_name_is_a_supported_mechanism(
    runner: LocalRunner, attr_polluter: Path
) -> None:
    report = verify(
        runner,
        attr_polluter,
        ATTR_POLLUTER,
        ATTR_VICTIM,
        ATTR_VICTIM_LOCATION,
        "attr:shared:SETTINGS",
    )
    assert report.verdict is Verdict.MECHANISM_SUPPORTED
    assert report.results(Recipe.RESTORE) == (ProbeResult.PASS,) * 3
    assert report.results(Recipe.SHAM) == (ProbeResult.TARGET_FAIL,) * 3
    assert report.results(Recipe.TRANSFER) == (ProbeResult.TARGET_FAIL,) * 3
    changed = {t.recipe: t.intervention_changed for t in report.trials}
    assert changed[Recipe.RESTORE] is True
    assert changed[Recipe.SHAM] is False
    assert changed[Recipe.TRANSFER] is True


def test_another_attribute_the_polluter_changes_leaves_only_the_order_witness(
    runner: LocalRunner, attr_polluter: Path
) -> None:
    report = verify(
        runner, attr_polluter, ATTR_POLLUTER, ATTR_VICTIM, ATTR_VICTIM_LOCATION, "attr:shared:OTHER"
    )
    assert report.verdict is Verdict.ORDER_WITNESS_ONLY
    assert report.results(Recipe.RESTORE) == (ProbeResult.TARGET_FAIL,) * 3
    assert report.results(Recipe.TRANSFER) == (ProbeResult.PASS,) * 3


def test_a_rebound_module_flag_behaves_like_the_environment_key_beside_it(
    runner: LocalRunner, two_channels: Path
) -> None:
    report = verify(
        runner, two_channels, TWO_POLLUTER, TWO_VICTIM, TWO_VICTIM_LOCATION, "attr:settings:enabled"
    )
    assert report.verdict is Verdict.ORDER_WITNESS_ONLY
    assert report.holds(Recipe.RESTORE)
    assert report.holds(Recipe.SHAM)
    assert report.results(Recipe.TRANSFER) == (ProbeResult.PASS,) * 3


@pytest.mark.parametrize(
    ("handle", "restore_reason", "transfer_reason"),
    [
        ("attr:shared:describe", InvalidReason.INTERVENTION_MISSING, InvalidReason.DONOR_INVALID),
        (
            "attr:never_imported:SETTINGS",
            InvalidReason.INTERVENTION_MISSING,
            InvalidReason.DONOR_INVALID,
        ),
    ],
    ids=["not-plain-data", "module-not-imported"],
)
def test_attributes_that_cannot_be_read_as_plain_data_give_invalid_arms(
    runner: LocalRunner,
    attr_polluter: Path,
    handle: str,
    restore_reason: InvalidReason,
    transfer_reason: InvalidReason,
) -> None:
    report = verify(
        runner, attr_polluter, ATTR_POLLUTER, ATTR_VICTIM, ATTR_VICTIM_LOCATION, handle, trials=1
    )
    by_recipe = {t.recipe: t.observation for t in report.trials}
    assert by_recipe[Recipe.RESTORE].result is ProbeResult.INVALID
    assert by_recipe[Recipe.RESTORE].reason is restore_reason
    assert by_recipe[Recipe.TRANSFER].reason is transfer_reason
    assert report.verdict is not Verdict.MECHANISM_SUPPORTED
