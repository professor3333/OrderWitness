"""Run an exact node order in a fresh pytest process on the local machine.

This runner provides process freshness and a scrubbed environment. It is
**not a sandbox**: the test code runs with the caller's user, filesystem and
network. Use it only for trusted fixture projects and development. Third-party
repositories must go through an isolated runner.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from orderwitness.recorder import GUEST_PLUGIN_DIR, PLUGIN_MODULE
from orderwitness.sandbox.command import order_file_text, pytest_argv, read_events, validate_order
from orderwitness.sandbox.process import execute
from orderwitness.sandbox.receipt import RunReceipt

DEFAULT_TIMEOUT_S = 15.0
SAFE_PATH = "/usr/local/bin:/usr/bin:/bin"


@dataclass(frozen=True)
class LocalRunner:
    """Fresh-process runner for trusted projects. See the module docstring."""

    python: Path
    timeout_s: float = DEFAULT_TIMEOUT_S
    hash_seed: str = "0"
    disabled_plugins: tuple[str, ...] = ()

    def run(self, project: Path, order: Sequence[str]) -> RunReceipt:
        requested = validate_order(order)
        project = project.resolve(strict=True)

        with tempfile.TemporaryDirectory(prefix="ow-run-") as scratch_name:
            scratch = Path(scratch_name)
            plugin_dir = scratch / "plugin"
            plugin_dir.mkdir()
            shutil.copy2(GUEST_PLUGIN_DIR / f"{PLUGIN_MODULE}.py", plugin_dir)
            home = scratch / "home"
            home.mkdir()
            events_path = scratch / "events.jsonl"
            order_path = scratch / "order.txt"
            order_path.write_text(order_file_text(requested), encoding="utf-8")

            # Anchor a relative interpreter path to the caller, not to the project the child
            # starts in. abspath, not realpath: a venv's python is a symlink, and following it
            # would launch the base interpreter without the venv's packages.
            argv = pytest_argv(
                os.path.abspath(self.python),
                rootdir=str(project),
                events_path=str(events_path),
                order_path=str(order_path),
                requested=requested,
                disabled_plugins=self.disabled_plugins,
            )
            env = self._env(plugin_dir, home)
            result = execute(argv, cwd=project, env=env, timeout_s=self.timeout_s)
            events, stream_error = read_events(events_path)

        return RunReceipt(
            requested=requested,
            events=events,
            exit_code=result.exit_code,
            timed_out=result.timed_out,
            wall_ms=result.wall_ms,
            output_tail=result.output_tail,
            output_truncated=result.output_truncated,
            stream_error=stream_error,
        )

    def _env(self, plugin_dir: Path, home: Path) -> dict[str, str]:
        """A fixed environment: nothing is inherited from the host process."""
        return {
            "PATH": SAFE_PATH,
            "HOME": str(home),
            "LC_ALL": "C",
            "PYTHONHASHSEED": self.hash_seed,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": str(plugin_dir),
        }
