from __future__ import annotations

import os
import stat
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

# Fixture projects are inputs for the runner, not part of this test suite.
collect_ignore_glob = ["fixtures/*"]


@pytest.fixture(autouse=True)
def leave_tmp_path_removable(request: pytest.FixtureRequest) -> Iterator[None]:
    """Make a test's read-only directories writable again, so pytest can remove old runs.

    Snapshot trees are kept read-only on purpose (ADR 0036). Left so, they stop pytest from
    deleting the temporary directories of earlier sessions.
    """
    root: Path | None = None
    if "tmp_path" in request.fixturenames:
        root = request.getfixturevalue("tmp_path")
    yield
    if root is None:
        return
    for top, directories, _ in os.walk(root, followlinks=False):
        for path in [Path(top), *(Path(top, d) for d in directories)]:
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode) and not mode & stat.S_IWUSR:
                path.chmod(mode | stat.S_IWUSR)


@dataclass(frozen=True)
class GuestInterpreter:
    """The interpreter that runs fixture projects, which may be older than this one."""

    python: Path
    python_version: str
    pytest_version: str


@pytest.fixture(scope="session")
def guest() -> GuestInterpreter:
    """Set OW_GUEST_PYTHON to run fixture projects under another interpreter and pytest."""
    python = Path(os.environ.get("OW_GUEST_PYTHON", sys.executable))
    probe = "import platform, pytest; print(platform.python_version()); print(pytest.__version__)"
    result = subprocess.run(
        [str(python), "-c", probe], capture_output=True, text=True, check=True, timeout=60
    )
    python_version, pytest_version = result.stdout.split()
    return GuestInterpreter(python, python_version, pytest_version)
