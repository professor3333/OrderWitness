"""Synthetic order-dependent tests of a src/ package: one test leaks an environment variable."""

import os

from greeter import greeting


def test_the_loud_style():
    os.environ["OW_GREETING_STYLE"] = "loud"
    assert greeting("ada") == "HELLO ADA!"


def test_an_unrelated_name():
    assert "Grace".lower() == "grace"


def test_the_default_style():
    assert greeting("ada") == "Hello ada"
