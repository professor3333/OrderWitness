import textwrap
from pathlib import Path

import pytest

from orderwitness.context.rank import rank_predecessors, victim_names

SOURCE = """
import os
import settings

def test_names_the_victims_key():
    os.environ["FEATURE_MODE"] = "on"

def test_literal_key():
    os.environ["UNRELATED_MODE"] = "on"

def test_computed_key(name):
    os.environ[name] = "on"

def test_module_attribute():
    settings.enabled = True

def test_harmless():
    assert 1 + 1 == 2

def test_victim():
    assert os.environ.get("FEATURE_MODE") is None
"""

ORDER = [
    "test_r.py::test_harmless",
    "test_r.py::test_module_attribute",
    "test_r.py::test_computed_key",
    "test_r.py::test_literal_key",
    "test_r.py::test_names_the_victims_key",
    "test_r.py::test_missing",
    "test_r.py::test_victim",
]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "test_r.py").write_text(textwrap.dedent(SOURCE))
    return tmp_path


def test_scores_follow_the_signal_order_and_keep_captured_order(project: Path) -> None:
    ranked = rank_predecessors(project, ORDER)
    assert [r.nodeid for r in ranked] == ORDER[:-1]
    assert [r.score for r in ranked] == [0, 1, 2, 3, 4, 0]


def test_reasons_say_what_was_found_and_where(project: Path) -> None:
    by_name = {r.nodeid.split("::")[1]: r for r in rank_predecessors(project, ORDER)}
    assert by_name["test_names_the_victims_key"].reasons == (
        "writes environment variable FEATURE_MODE, which the victim names (line 6)",
    )
    assert by_name["test_literal_key"].reasons == (
        "writes environment variable UNRELATED_MODE (line 9)",
    )
    assert by_name["test_module_attribute"].reasons == ("assigns settings.enabled (line 15)",)
    assert by_name["test_harmless"].reasons == ("no shared-state write found",)
    assert by_name["test_missing"].reasons == ("not read: definition not found",)


def test_an_order_without_predecessors_is_refused(project: Path) -> None:
    with pytest.raises(ValueError, match="predecessor"):
        rank_predecessors(project, ["test_r.py::test_victim"])


def test_the_victims_names_are_the_string_literals_of_its_code(project: Path) -> None:
    assert victim_names(project, ORDER[-1]) == frozenset({"FEATURE_MODE"})
    assert victim_names(project, "test_r.py::test_missing") == frozenset()
