"""Synthetic order-dependent tests: the victim fails only when two channels are both set."""

import os

import settings


def test_turns_both_channels_on():
    os.environ["OW_MODE"] = "strict"
    settings.enabled = True


def test_tolerates_one_channel():
    assert not (os.environ.get("OW_MODE") == "strict" and settings.enabled)
