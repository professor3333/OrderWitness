"""A drafted control qualifies only when every replay gives what its kind says is true."""

import pytest

from orderwitness.curation.controls import ControlKind, ControlReport
from orderwitness.models.enums import Phase, ProbeResult
from orderwitness.models.signature import FailureSignature
from orderwitness.probe.classify import InvalidReason, Observation
from orderwitness.probe.confirm import ConfirmationReport
from orderwitness.probe.witness import Recipe, Trial

VICTIM = "t.py::test_v"
ORDER = ("t.py::test_a", "t.py::test_p", VICTIM)
TRUE = FailureSignature(
    phase=Phase.CALL, exception_type="builtins.AssertionError", location="t.py:9"
)
REPORTED = {
    ControlKind.ORDER_PASSES: TRUE,
    ControlKind.FAILS_ALONE: TRUE,
    ControlKind.OTHER_SIGNATURE: TRUE.model_copy(update={"phase": Phase.SETUP}),
}
PASS = Observation(result=ProbeResult.PASS)
TARGET = Observation(result=ProbeResult.TARGET_FAIL, victim_signature=TRUE)
OTHER = Observation(result=ProbeResult.OTHER_FAIL, victim_signature=TRUE)
ELSEWHERE = Observation(
    result=ProbeResult.OTHER_FAIL,
    victim_signature=TRUE.model_copy(update={"location": "t.py:10"}),
)
UNRECORDED = Observation(result=ProbeResult.OTHER_FAIL)
LATE = Observation(result=ProbeResult.INVALID, reason=InvalidReason.TIMED_OUT)
EXPECTED = {
    ControlKind.ORDER_PASSES: (PASS, PASS),
    ControlKind.FAILS_ALONE: (TARGET, TARGET),
    ControlKind.OTHER_SIGNATURE: (PASS, OTHER),
}


def report(
    kind: ControlKind, alone: list[Observation], in_order: list[Observation]
) -> ControlReport:
    arms = [(Recipe.ALONE, o) for o in alone] + [(Recipe.PREFIX, o) for o in in_order]
    return ControlReport(
        schema_version=1,
        kind=kind,
        confirmation=ConfirmationReport(
            incident_digest="0" * 64,
            victim=VICTIM,
            order=ORDER,
            target=REPORTED[kind],
            seed=301,
            trials_per_arm=3,
            trials=tuple(
                Trial(
                    index=index,
                    recipe=recipe,
                    observation=observation,
                    actual_order=ORDER if recipe is Recipe.PREFIX else (VICTIM,),
                    wall_ms=900,
                )
                for index, (recipe, observation) in enumerate(arms)
            ),
        ),
    )


@pytest.mark.parametrize("kind", list(ControlKind))
def test_a_control_qualifies_when_every_replay_agrees_with_its_kind(kind: ControlKind) -> None:
    alone, in_order = EXPECTED[kind]
    qualified = report(kind, [alone] * 3, [in_order] * 3)
    assert qualified.qualified
    assert ControlReport.model_validate_json(qualified.model_dump_json()) == qualified


@pytest.mark.parametrize("kind", list(ControlKind))
def test_no_control_is_an_incident_that_confirms(kind: ControlKind) -> None:
    alone, in_order = EXPECTED[kind]
    assert not report(kind, [alone] * 3, [in_order] * 3).confirmation.confirmed


@pytest.mark.parametrize("kind", list(ControlKind))
def test_a_real_order_dependent_failure_never_qualifies(kind: ControlKind) -> None:
    assert not report(kind, [PASS] * 3, [TARGET] * 3).qualified


@pytest.mark.parametrize("stray", [PASS, TARGET, OTHER, ELSEWHERE, UNRECORDED, LATE])
@pytest.mark.parametrize("kind", list(ControlKind))
def test_one_stray_replay_disqualifies_a_control(kind: ControlKind, stray: Observation) -> None:
    alone, in_order = EXPECTED[kind]
    if stray != alone:
        assert not report(kind, [alone, stray, alone], [in_order] * 3).qualified
    if stray != in_order:
        assert not report(kind, [alone] * 3, [in_order, in_order, stray]).qualified


@pytest.mark.parametrize("kind", list(ControlKind))
def test_a_missing_replay_disqualifies_a_control(kind: ControlKind) -> None:
    alone, in_order = EXPECTED[kind]
    assert not report(kind, [alone] * 2, [in_order] * 3).qualified
    assert not report(kind, [alone] * 3, []).qualified
