"""The fixed policy's order for restoring the keys a polluter writes."""

import pytest

from orderwitness.controller.pack import StateOption
from orderwitness.controller.policy import restore_order, words
from orderwitness.models.handle import StateHandle

CONFIG_BETTER = "tests/test___init__.py::TestLinuxNoXDG::test_noxdg_cache"


def options(*names: str) -> list[StateOption]:
    return [
        StateOption(id=f"H{index}", handle=StateHandle(kind="env", name=name), writers=(2,))
        for index, name in enumerate(names, start=1)
    ]


def names(ordered: tuple[StateOption, ...]) -> list[str]:
    return [option.handle.name for option in ordered]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (CONFIG_BETTER, {"init", "linux", "no", "xdg", "noxdg", "cache"}),
        ("XDG_CACHE_HOME", {"xdg", "cache", "home"}),
        ("t.py::test_victim[param-1]", {"victim", "param"}),
        ("HTTPServerTest::test_v2", {"http", "server"}),
    ],
)
def test_words_split_at_case_changes_and_punctuation_and_drop_generic_ones(
    text: str, expected: set[str]
) -> None:
    assert words(text) == expected


def test_the_key_sharing_most_words_with_the_victim_is_restored_first() -> None:
    written = options("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")
    ordered = restore_order(written, CONFIG_BETTER, named=frozenset())
    assert names(ordered) == ["XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME"]


def test_a_key_the_victim_names_comes_before_any_overlap() -> None:
    written = options("XDG_CACHE_HOME", "OW_UNRELATED_SETTING")
    ordered = restore_order(written, CONFIG_BETTER, named=frozenset({"OW_UNRELATED_SETTING"}))
    assert names(ordered) == ["OW_UNRELATED_SETTING", "XDG_CACHE_HOME"]


def test_with_no_signal_the_issue_order_stands() -> None:
    written = options("OW_DECOY", "OW_STATE", "OW_OTHER")
    ordered = restore_order(written, "t.py::test_victim", named=frozenset({"unrelated"}))
    assert ordered == tuple(written)
