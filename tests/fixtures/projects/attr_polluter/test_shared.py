"""Synthetic order-dependent tests: shared state is a module dict bound under a second name."""

import shared
from shared import SETTINGS


def test_switches_to_strict_mode():
    SETTINGS["mode"] = "strict"
    shared.OTHER["seen"].append("strict")


def test_expects_default_mode():
    assert SETTINGS["mode"] == "default"


def test_unrelated_arithmetic():
    assert 1 + 1 == 2
