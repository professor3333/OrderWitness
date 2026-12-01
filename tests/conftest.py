from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

# Fixture projects are inputs for the runner, not part of this test suite.
collect_ignore_glob = ["fixtures/*"]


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
