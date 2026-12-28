"""Node IDs and expectations for the bundled fixture projects."""

from pathlib import Path

FIXTURE_PROJECTS = Path(__file__).resolve().parents[1] / "fixtures" / "projects"

POLLUTER = "test_settings.py::test_enables_feature_flag"
UNRELATED = "test_settings.py::test_unrelated_arithmetic"
VICTIM = "test_settings.py::test_feature_flag_defaults_off"
VICTIM_LOCATION = "test_settings.py:16"

# two_channels: the victim fails only when an environment key and a module flag are both set.
TWO_POLLUTER = "test_channels.py::test_turns_both_channels_on"
TWO_VICTIM = "test_channels.py::test_tolerates_one_channel"
TWO_VICTIM_LOCATION = "test_channels.py:14"

# attr_polluter: the victim reads a module dict through `from shared import SETTINGS`.
ATTR_POLLUTER = "test_shared.py::test_switches_to_strict_mode"
ATTR_VICTIM = "test_shared.py::test_expects_default_mode"
ATTR_VICTIM_LOCATION = "test_shared.py:13"

# src_layout: the package lives under src/, so nothing collects unless src is on the import path.
SRC_POLLUTER = "tests/test_greeter.py::test_the_loud_style"
SRC_UNRELATED = "tests/test_greeter.py::test_an_unrelated_name"
SRC_VICTIM = "tests/test_greeter.py::test_the_default_style"
SRC_VICTIM_LOCATION = "tests/test_greeter.py:18"
