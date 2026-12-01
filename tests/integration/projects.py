"""Node IDs and expectations for the bundled fixture projects."""

from pathlib import Path

FIXTURE_PROJECTS = Path(__file__).resolve().parents[1] / "fixtures" / "projects"

POLLUTER = "test_settings.py::test_enables_feature_flag"
UNRELATED = "test_settings.py::test_unrelated_arithmetic"
VICTIM = "test_settings.py::test_feature_flag_defaults_off"
VICTIM_LOCATION = "test_settings.py:16"
