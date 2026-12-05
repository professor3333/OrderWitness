import shutil
import stat
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from orderwitness.models.handle import StateHandle
from orderwitness.sandbox import LocalRunner
from orderwitness.sandbox.intervention import HandleState, Intervention
from orderwitness.sandbox.receipt import RunReceipt
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, generate_key

STAMP = "sha256:" + "5" * 64
"""Stands in for an image ID so the verifier's logic can be exercised on local replays."""


@dataclass(frozen=True)
class StampedRunner:
    """Real local replays whose receipts carry a fixed image ID."""

    inner: LocalRunner

    def run(
        self, project: Path, order: Sequence[str], intervention: Intervention | None = None
    ) -> RunReceipt:
        return self.inner.run(project, order, intervention).model_copy(update={"image": STAMP})

    def capture(
        self, project: Path, order: Sequence[str], handle: StateHandle, node: str
    ) -> tuple[RunReceipt, HandleState | None]:
        receipt, state = self.inner.capture(project, order, handle, node)
        return receipt.model_copy(update={"image": STAMP}), state


@pytest.fixture
def key_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "verifier-keys"
    generate_key(directory)
    assert (directory / PUBLIC_KEY_FILE).is_file()
    return directory


@pytest.fixture
def project(env_polluter: Path, tmp_path: Path) -> Path:
    """A writable copy of the env_polluter fixture project."""
    copy = tmp_path / "project"
    shutil.copytree(
        env_polluter, copy, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache")
    )
    for path in [copy, *copy.rglob("*")]:
        path.chmod(path.stat().st_mode | stat.S_IWUSR)
    return copy
