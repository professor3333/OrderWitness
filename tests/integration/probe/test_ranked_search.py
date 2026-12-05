from pathlib import Path

from orderwitness.context.rank import rank_predecessors
from orderwitness.probe.search import (
    DEFAULT_BUDGET,
    SearchReport,
    SearchStatus,
    Strategy,
    search_polluter,
)
from orderwitness.sandbox import LocalRunner
from tests.integration.probe.test_search import (
    INTERACTION,
    WIDE,
    WIDE_LOCATION,
    WIDE_ORDER,
    make_project,
    target,
)

MISLEADING = {
    "toggles.py": "enabled = False\n\ndef enable():\n    global enabled\n    enabled = True\n",
    "test_misleading.py": """
        import os

        import toggles

        def test_decoy_names_the_key_but_cleans_up():
            os.environ["OW_RANK_MODE"] = "on"
            del os.environ["OW_RANK_MODE"]

        def test_unrelated():
            pass

        def test_real_polluter_acts_through_another_module():
            toggles.enable()

        def test_also_unrelated():
            pass

        def test_victim():
            assert "OW_RANK_MODE" not in os.environ
            assert not toggles.enabled
    """,
}
MISLEADING_ORDER = [
    "test_misleading.py::test_decoy_names_the_key_but_cleans_up",
    "test_misleading.py::test_unrelated",
    "test_misleading.py::test_real_polluter_acts_through_another_module",
    "test_misleading.py::test_also_unrelated",
    "test_misleading.py::test_victim",
]

DECOY = {
    "test_decoy.py": """
        import os

        def test_computed_decoy():
            name = "OW_DECOY_" + "X"
            os.environ[name] = "1"

        def test_one():
            pass

        def test_literal_polluter():
            os.environ["OW_REAL_SETTING"] = "1"

        def test_two():
            pass

        def test_victim():
            assert os.environ.get("OW_REAL" + "_SETTING") is None
    """,
}
DECOY_ORDER = [
    "test_decoy.py::test_computed_decoy",
    "test_decoy.py::test_one",
    "test_decoy.py::test_literal_polluter",
    "test_decoy.py::test_two",
    "test_decoy.py::test_victim",
]


def ranked(
    runner: LocalRunner,
    project: Path,
    order: list[str],
    location: str,
    budget: int = DEFAULT_BUDGET,
) -> SearchReport:
    ranking = rank_predecessors(project, order)
    return search_polluter(runner, project, order, target(location), ranking=ranking, budget=budget)


def test_a_direct_key_match_is_confirmed_in_three_replays(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(tmp_path, WIDE)
    plain = search_polluter(runner, project, WIDE_ORDER, target(WIDE_LOCATION))
    report = ranked(runner, project, WIDE_ORDER, WIDE_LOCATION)
    assert report.strategy is Strategy.RANKED
    assert report.polluter == plain.polluter == "test_wide.py::test_sets_mode"
    assert len(report.probes) == 3
    assert len(plain.probes) > len(report.probes)
    (hypothesis,) = report.hypotheses
    assert (hypothesis.threshold, hypothesis.suspects, hypothesis.held) == (
        4,
        ("test_wide.py::test_sets_mode",),
        True,
    )


def test_a_stronger_literal_write_outranks_a_computed_decoy(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(tmp_path, DECOY)
    report = ranked(runner, project, DECOY_ORDER, "test_decoy.py:18")
    assert report.polluter == "test_decoy.py::test_literal_polluter"
    assert [(h.threshold, h.held) for h in report.hypotheses] == [(3, True)]
    assert len(report.probes) == 3


def test_a_misleading_ranking_records_the_failed_hypothesis_and_falls_back(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(tmp_path, MISLEADING)
    report = ranked(runner, project, MISLEADING_ORDER, "test_misleading.py:21")
    assert report.status is SearchStatus.POLLUTER_FOUND
    assert report.polluter == "test_misleading.py::test_real_polluter_acts_through_another_module"
    (failed,) = report.hypotheses
    assert failed.held is False
    assert failed.suspects == ("test_misleading.py::test_decoy_names_the_key_but_cleans_up",)
    plain = search_polluter(runner, project, MISLEADING_ORDER, target("test_misleading.py:21"))
    assert plain.polluter == report.polluter
    assert len(report.probes) <= len(plain.probes) + 1


def test_an_interaction_is_found_inside_the_widest_suspect_set(
    runner: LocalRunner, tmp_path: Path
) -> None:
    project = make_project(tmp_path, INTERACTION)
    order = [
        "test_pair.py::test_sets_env",
        "test_pair.py::test_unrelated_one",
        "test_pair.py::test_sets_module_flag",
        "test_pair.py::test_unrelated_two",
        "test_pair.py::test_needs_both_channels_off",
    ]
    report = ranked(runner, project, order, "test_pair.py:19")
    assert report.status is SearchStatus.INTERACTION
    assert report.minimal == ("test_pair.py::test_sets_env", "test_pair.py::test_sets_module_flag")
    assert [h.held for h in report.hypotheses] == [False, True]


def test_hypotheses_share_the_budget(runner: LocalRunner, tmp_path: Path) -> None:
    project = make_project(tmp_path, MISLEADING)
    report = ranked(runner, project, MISLEADING_ORDER, "test_misleading.py:21", budget=2)
    assert report.status is SearchStatus.BUDGET_EXHAUSTED
    assert len(report.probes) == 2
    assert report.hypotheses == ()
