from __future__ import annotations

import shutil
import stat
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from orderwitness.sandbox import LocalRunner

FIXTURE_PROJECTS = Path(__file__).resolve().parents[2] / "fixtures" / "projects"

POLLUTER = "test_settings.py::test_enables_feature_flag"
UNRELATED = "test_settings.py::test_unrelated_arithmetic"
VICTIM = "test_settings.py::test_feature_flag_defaults_off"
VICTIM_LOCATION = "test_settings.py:16"


def _set_writable(root: Path, writable: bool) -> None:
    for path in [root, *root.rglob("*")]:
        mode = path.stat().st_mode
        write_bits = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH
        path.chmod(mode | stat.S_IWUSR if writable else mode & ~write_bits)


@pytest.fixture
def env_polluter(tmp_path: Path) -> Iterator[Path]:
    """A read-only copy of the env_polluter fixture project."""
    project = tmp_path / "env_polluter"
    shutil.copytree(FIXTURE_PROJECTS / "env_polluter", project)
    _set_writable(project, writable=False)
    yield project
    _set_writable(project, writable=True)


@pytest.fixture
def runner() -> LocalRunner:
    return LocalRunner(python=Path(sys.executable))
