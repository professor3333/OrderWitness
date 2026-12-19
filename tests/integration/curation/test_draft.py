from dataclasses import replace
from pathlib import Path

import pytest

from orderwitness.curation import reconstruct_order
from orderwitness.curation.incident import Draft, DraftStatus, draft_incident, runner_config
from orderwitness.models.incident import Provenance
from orderwitness.probe.confirm import confirm_incident
from orderwitness.sandbox import LocalRunner
from tests.integration.probe.test_search import WIDE, make_project
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION

REPOSITORY = "https://example.invalid/fixtures/project"
REVISION = "0" * 40


def draft(runner: LocalRunner, project: Path, polluter: str, victim: str, seed: int = 301) -> Draft:
    return draft_incident(
        runner,
        project,
        repository=REPOSITORY,
        revision=REVISION,
        runner_config=runner_config("3.12", "9.2.0"),
        polluter=polluter,
        victim=victim,
        seed=seed,
    )


def test_a_recorded_pair_becomes_an_incident_that_confirms(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(tmp_path, WIDE)
    result = draft(
        runner, project, "test_wide.py::test_sets_mode", "test_wide.py::test_expects_no_mode"
    )
    assert result.status is DraftStatus.DRAFTED
    incident = result.incident
    assert incident is not None
    assert incident.provenance is Provenance.RECONSTRUCTED
    assert incident.order[-1] == "test_wide.py::test_expects_no_mode"
    assert "test_wide.py::test_sets_mode" in incident.order
    assert len(incident.order) == 14
    assert result.collected == 14
    report = confirm_incident(runner, project, incident, seed=1)
    assert report.confirmed


def test_the_target_signature_comes_from_the_pair_run(
    runner: LocalRunner, env_polluter: Path
) -> None:
    result = draft(runner, env_polluter, POLLUTER, VICTIM)
    assert result.incident is not None
    assert result.incident.signature.location == VICTIM_LOCATION
    assert result.incident.signature.exception_type == "builtins.AssertionError"


def test_each_screening_failure_has_its_own_status(
    runner: LocalRunner, env_polluter: Path, tmp_path: Path
) -> None:
    absent = "test_settings.py::test_absent"
    assert draft(runner, env_polluter, absent, VICTIM).status is DraftStatus.PAIR_NOT_COLLECTED
    assert draft(runner, env_polluter, UNRELATED, VICTIM).status is DraftStatus.PAIR_PASSES
    (tmp_path / "failing").mkdir()
    (tmp_path / "broken").mkdir()
    failing = make_project(
        tmp_path / "failing",
        {"test_f.py": "def test_p():\n    pass\n\ndef test_v():\n    assert False\n"},
    )
    result = draft(runner, failing, "test_f.py::test_p", "test_f.py::test_v")
    assert result.status is DraftStatus.VICTIM_FAILS_ALONE
    assert result.reason == (
        "victim alone: fails in call with builtins.AssertionError at test_f.py:5"
    )
    broken = make_project(
        tmp_path / "broken",
        {"test_ok.py": "def test_a():\n    pass\n", "test_bad.py": "def test_b(:\n"},
    )
    result = draft(runner, broken, "test_ok.py::test_a", "test_ok.py::test_a")
    assert result.status is DraftStatus.COLLECTION_FAILED
    assert result.reason == "collection errors in test_bad.py"


FLAKY_NEIGHBOUR = {
    "test_n.py": """
        import os

        def test_sets_mode():
            os.environ["OW_DRAFT_MODE"] = "on"

        def test_always_fails():
            assert False

        def test_fine():
            pass

        def test_victim():
            assert "OW_DRAFT_MODE" not in os.environ
    """,
}


def test_unrelated_tests_that_do_not_pass_are_dropped(runner: LocalRunner, tmp_path: Path) -> None:
    project = make_project(tmp_path, FLAKY_NEIGHBOUR)
    result = draft(runner, project, "test_n.py::test_sets_mode", "test_n.py::test_victim")
    assert result.status is DraftStatus.DRAFTED
    assert result.dropped == ("test_n.py::test_always_fails",)
    assert result.incident is not None
    assert "test_n.py::test_always_fails" not in result.incident.order
    assert confirm_incident(runner, project, result.incident, seed=1).confirmed


CLEANER = {
    "test_c.py": """
        import os

        def test_sets_mode():
            os.environ["OW_DRAFT_MODE"] = "on"

        def test_cleans_up():
            os.environ.pop("OW_DRAFT_MODE", None)

        def test_victim():
            assert "OW_DRAFT_MODE" not in os.environ
    """,
}


def test_a_sampled_cleaner_that_masks_the_failure_is_reported(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(tmp_path, CLEANER)
    nodes = ["test_c.py::test_sets_mode", "test_c.py::test_cleans_up", "test_c.py::test_victim"]
    seed = next(
        s
        for s in range(100)
        if reconstruct_order(nodes, nodes[0], nodes[2], unrelated=1, seed=s)[1] == nodes[1]
    )
    result = draft(runner, project, nodes[0], nodes[2], seed=seed)
    assert result.status is DraftStatus.ORDER_DOES_NOT_FAIL
    assert "pass" in result.reason
    assert result.incident is None


SHORT_S = 8.0
"""Long enough for a fixture project on a busy machine; a test that hangs costs this once."""

CUT_SHORT = """
        import os
        import time

        def test_sets_mode():
            os.environ["OW_DRAFT_MODE"] = "on"

        def test_always_fails():
            assert False

        def test_never_returns():
            {ending}

        def test_fine():
            pass

        def test_also_fine():
            pass

        def test_victim():
            assert "OW_DRAFT_MODE" not in os.environ
    """


@pytest.mark.parametrize("ending", ["time.sleep(600)", "os._exit(3)"], ids=["hangs", "crashes"])
def test_a_replay_that_is_cut_short_drops_only_tests_that_ran(
    runner: LocalRunner, tmp_path: Path, ending: str
) -> None:
    project = make_project(tmp_path, {"test_h.py": CUT_SHORT.replace("{ending}", ending)})
    names = ["sets_mode", "always_fails", "never_returns", "fine", "also_fine", "victim"]
    nodes = [f"test_h.py::test_{name}" for name in names]
    polluter, failing, endless, victim = nodes[0], nodes[1], nodes[2], nodes[-1]

    def unreached(seed: int) -> int:
        """Tests between the one that never returns and the victim, if a failing one runs first."""
        order = reconstruct_order(nodes, polluter, victim, unrelated=4, seed=seed)
        before = order.index(failing) < order.index(endless)
        return len(order) - order.index(endless) - 2 if before else 0

    seed = next(s for s in range(200) if unreached(s) >= 2)
    result = draft(replace(runner, timeout_s=SHORT_S), project, polluter, victim, seed=seed)
    assert result.status is DraftStatus.DRAFTED, result.reason
    assert result.dropped == (failing, endless)
    assert result.incident is not None
    assert set(result.incident.order) == set(nodes) - {failing, endless}


def test_a_victim_that_never_returns_drops_nothing(runner: LocalRunner, tmp_path: Path) -> None:
    project = make_project(
        tmp_path,
        {
            "test_w.py": """
                import os
                import time

                def test_sets_mode():
                    os.environ["OW_DRAFT_MODE"] = "on"

                def test_fine():
                    os.environ["OW_DRAFT_WAIT"] = "on"

                def test_victim():
                    if "OW_DRAFT_WAIT" in os.environ:
                        time.sleep(600)
                    assert "OW_DRAFT_MODE" not in os.environ
            """
        },
    )
    impatient = replace(runner, timeout_s=SHORT_S)
    result = draft(impatient, project, "test_w.py::test_sets_mode", "test_w.py::test_victim")
    assert result.status is DraftStatus.ORDER_DOES_NOT_FAIL
    assert result.dropped == ()
    assert "timed_out" in result.reason
