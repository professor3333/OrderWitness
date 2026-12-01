from __future__ import annotations

import shutil
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest

from orderwitness.sandbox import LocalRunner
from tests.conftest import GuestInterpreter
from tests.integration.projects import FIXTURE_PROJECTS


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
def runner(guest: GuestInterpreter) -> LocalRunner:
    return LocalRunner(python=guest.python)
