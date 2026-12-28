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


def _read_only_copy(name: str, tmp_path: Path) -> Iterator[Path]:
    project = tmp_path / name
    shutil.copytree(FIXTURE_PROJECTS / name, project)
    _set_writable(project, writable=False)
    yield project
    _set_writable(project, writable=True)


@pytest.fixture
def env_polluter(tmp_path: Path) -> Iterator[Path]:
    """A read-only copy of the env_polluter fixture project."""
    yield from _read_only_copy("env_polluter", tmp_path)


@pytest.fixture
def two_channels(tmp_path: Path) -> Iterator[Path]:
    """A read-only copy of the two_channels fixture project."""
    yield from _read_only_copy("two_channels", tmp_path)


@pytest.fixture
def attr_polluter(tmp_path: Path) -> Iterator[Path]:
    """A read-only copy of the attr_polluter fixture project."""
    yield from _read_only_copy("attr_polluter", tmp_path)


@pytest.fixture
def src_layout(tmp_path: Path) -> Iterator[Path]:
    """A read-only copy of the src_layout fixture project."""
    yield from _read_only_copy("src_layout", tmp_path)


@pytest.fixture
def runner(guest: GuestInterpreter) -> LocalRunner:
    return LocalRunner(python=guest.python)


WRITER_NODE = "test_writer.py::test_writes_into_the_working_directory"
_WRITER_SOURCE = """from pathlib import Path


def test_writes_into_the_working_directory():
    Path("output.npz").write_text("data")
    assert Path("output.npz").read_text() == "data"
"""


@pytest.fixture
def writer(tmp_path: Path) -> Iterator[Path]:
    """A read-only project whose only test writes a file into its working directory."""
    project = tmp_path / "writer"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "test_writer.py").write_text(_WRITER_SOURCE)
    for path in project.iterdir():
        path.chmod(0o444)
    project.chmod(0o555)
    yield project
    project.chmod(0o755)
