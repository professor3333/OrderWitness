"""Synthetic order-dependent tests: one test leaks an environment variable."""

import os


def test_enables_feature_flag():
    os.environ["OW_FEATURE_FLAG"] = "on"
    assert os.environ["OW_FEATURE_FLAG"] == "on"


def test_unrelated_arithmetic():
    assert 2 + 2 == 4


def test_feature_flag_defaults_off():
    assert "OW_FEATURE_FLAG" not in os.environ
