"""Drafting negative controls from real pytest runs of small fixture projects."""

from pathlib import Path

import pytest

from orderwitness.curation import reconstruct_order
from orderwitness.curation.controls import (
    ControlDraft,
    ControlKind,
    ControlReport,
    draft_control,
)
from orderwitness.curation.incident import runner_config
from orderwitness.models.enums import Phase
from orderwitness.probe.confirm import confirm_incident
from orderwitness.sandbox import LocalRunner
from tests.integration.probe.test_search import make_project

MODULE = "test_c.py"
POLLUTER, CLEANER, VICTIM = (f"{MODULE}::test_{n}" for n in ("sets_mode", "cleans_up", "victim"))
BROKEN = f"{MODULE}::test_always_fails"
PROJECT = {
    MODULE: """
        import os

        def test_sets_mode():
            os.environ["OW_CONTROL_MODE"] = "on"

        def test_cleans_up():
            os.environ.pop("OW_CONTROL_MODE", None)

        def test_always_fails():
            assert False

        def test_fine():
            pass

        def test_victim():
            assert "OW_CONTROL_MODE" not in os.environ
    """,
}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    return make_project(tmp_path, PROJECT)


def draft(
    runner: LocalRunner,
    project: Path,
    kind: ControlKind,
    victim: str,
    polluter: str | None = None,
    seed: int = 0,
) -> ControlDraft:
    return draft_control(
        runner,
        project,
        kind,
        repository="https://example.invalid/fixtures/project",
        revision="0" * 40,
        runner_config=runner_config("3.12", "9.2.0"),
        victim=victim,
        polluter=polluter,
        seed=seed,
    )


def qualified(runner: LocalRunner, project: Path, drafted: ControlDraft) -> bool:
    assert drafted.incident is not None, drafted.reason
    confirmation = confirm_incident(runner, project, drafted.incident, seed=1)
    return ControlReport(schema_version=1, kind=drafted.kind, confirmation=confirmation).qualified


@pytest.mark.parametrize("cleaned", [True, False])
def test_an_order_is_a_control_only_when_the_cleaner_runs_after_the_polluter(
    runner: LocalRunner, project: Path, cleaned: bool
) -> None:
    passing = [POLLUTER, CLEANER, f"{MODULE}::test_fine", VICTIM]

    def cleans(seed: int) -> bool:
        order = reconstruct_order(passing, POLLUTER, VICTIM, unrelated=2, seed=seed)
        return order.index(POLLUTER) < order.index(CLEANER)

    seed = next(s for s in range(100) if cleans(s) is cleaned)
    drafted = draft(runner, project, ControlKind.ORDER_PASSES, VICTIM, POLLUTER, seed)
    assert drafted.dropped == (BROKEN,)
    assert qualified(runner, project, drafted) is cleaned


def test_a_test_that_fails_with_nothing_before_it_is_a_control(
    runner: LocalRunner, project: Path
) -> None:
    drafted = draft(runner, project, ControlKind.FAILS_ALONE, BROKEN)
    assert drafted.incident is not None
    assert drafted.incident.order[-1] == BROKEN
    assert len(drafted.incident.order) >= 4
    assert qualified(runner, project, drafted)


def test_a_failure_reported_in_another_phase_is_a_control(
    runner: LocalRunner, project: Path
) -> None:
    drafted = draft(runner, project, ControlKind.OTHER_SIGNATURE, VICTIM, POLLUTER)
    assert drafted.incident is not None
    assert drafted.incident.order[-2:] == (POLLUTER, VICTIM)
    assert drafted.incident.signature.phase is Phase.SETUP
    assert drafted.incident.signature.location == f"{MODULE}:17"
    assert qualified(runner, project, drafted)


def test_a_control_that_cannot_be_built_says_why(
    runner: LocalRunner, project: Path, tmp_path: Path
) -> None:
    fine = f"{MODULE}::test_fine"
    cases = [
        (draft(runner, project, ControlKind.FAILS_ALONE, VICTIM), "the victim alone passes"),
        (
            draft(runner, project, ControlKind.ORDER_PASSES, VICTIM, fine),
            "the victim after the polluter passes",
        ),
        (
            draft(runner, project, ControlKind.ORDER_PASSES, VICTIM, BROKEN),
            "the victim after the polluter: invalid run (predecessor_not_clean)",
        ),
        (
            draft(runner, project, ControlKind.FAILS_ALONE, f"{MODULE}::test_gone"),
            f"not collected: {MODULE}::test_gone",
        ),
    ]
    for drafted, reason in cases:
        assert drafted.incident is None
        assert drafted.reason == reason
    (tmp_path / "lone").mkdir()
    lone = make_project(tmp_path / "lone", {"test_l.py": "def test_only():\n    assert False\n"})
    drafted = draft(runner, lone, ControlKind.FAILS_ALONE, "test_l.py::test_only")
    assert drafted.reason == "no other test passes, so the order has no predecessor"


def test_a_polluter_is_named_exactly_when_the_kind_needs_one(
    runner: LocalRunner, project: Path
) -> None:
    with pytest.raises(ValueError, match="takes no polluter"):
        draft(runner, project, ControlKind.FAILS_ALONE, VICTIM, POLLUTER)
    with pytest.raises(ValueError, match="needs a polluter"):
        draft(runner, project, ControlKind.ORDER_PASSES, VICTIM)
