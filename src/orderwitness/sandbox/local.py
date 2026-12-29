"""Run an exact node order in a fresh pytest process on the local machine.

This runner provides process freshness and a scrubbed environment. It is
**not a sandbox**: the test code runs with the caller's user, filesystem and
network. Use it only for trusted fixture projects and development. Third-party
repositories must go through an isolated runner.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from orderwitness.models.handle import StateHandle
from orderwitness.models.incident import (
    RunnerConfig,
    Workspace,
    check_distributions,
    check_environment,
    check_source_roots,
)
from orderwitness.recorder import GUEST_PLUGIN_DIR, PLUGIN_MODULE
from orderwitness.sandbox.command import (
    GuestSession,
    collection_paths,
    import_path,
    observe_spec_text,
    order_file_text,
    pytest_argv,
    read_events,
    validate_order,
    validate_paths,
    write_distributions,
)
from orderwitness.sandbox.intervention import HandleState, Intervention
from orderwitness.sandbox.process import execute
from orderwitness.sandbox.receipt import CollectionResult, RunReceipt

DEFAULT_TIMEOUT_S = 15.0
SAFE_PATH = "/usr/local/bin:/usr/bin:/bin"


@dataclass(frozen=True)
class LocalRunner:
    """Fresh-process runner for trusted projects. See the module docstring."""

    python: Path
    timeout_s: float = DEFAULT_TIMEOUT_S
    hash_seed: str = "0"
    disabled_plugins: tuple[str, ...] = ()
    project_environment: Mapping[str, str] = field(default_factory=dict)
    scratch_copy: bool = False
    """Run in a writable copy of the project inside the run's temporary directory."""
    source_roots: tuple[str, ...] = ()
    """Project directories put on the import path, after the recorder."""
    distributions: tuple[str, ...] = ()
    """The project's own packages, each ``NAME==VERSION``, that tests see as installed."""
    bare_command_line: bool = False
    """Hide the runner's options from tests that read ``sys.argv``."""

    def __post_init__(self) -> None:
        check_environment(self.project_environment)
        check_source_roots(self.source_roots)
        check_distributions(self.distributions)

    @classmethod
    def for_config(cls, python: Path, config: RunnerConfig) -> Self:
        """A runner that replays as the incident's configuration says."""
        return cls(
            python=python,
            hash_seed=config.hash_seed or "0",
            disabled_plugins=config.disabled_plugins,
            project_environment=config.environment,
            scratch_copy=config.workspace is Workspace.SCRATCH_COPY,
            source_roots=config.source_roots,
            distributions=config.distributions,
            bare_command_line=config.bare_command_line,
        )

    def run(
        self,
        project: Path,
        order: Sequence[str],
        intervention: Intervention | None = None,
        *,
        observe: str | None = None,
    ) -> RunReceipt:
        """Run ``order``; with ``observe``, report which attributes changed before that node."""
        requested = validate_order(order)
        session = self._session(project, requested, (), intervention, observe)
        return RunReceipt.from_session(requested, session)

    def capture(
        self, project: Path, order: Sequence[str], handle: StateHandle, node: str
    ) -> tuple[RunReceipt, HandleState | None]:
        """Run a donor order and capture ``handle`` after ``node``'s teardown."""
        requested = validate_order(order)
        intervention = Intervention("capture", handle, node)
        session = self._session(project, requested, (), intervention)
        return RunReceipt.from_session(requested, session), session.captured

    def collect(self, project: Path, paths: Sequence[str] = ()) -> CollectionResult:
        """List node IDs in pytest's natural order without running any test."""
        return CollectionResult.from_session(self._session(project, None, validate_paths(paths)))

    def _session(
        self,
        project: Path,
        requested: tuple[str, ...] | None,
        paths: tuple[str, ...],
        intervention: Intervention | None = None,
        observe: str | None = None,
    ) -> GuestSession:
        project = project.resolve(strict=True)
        with tempfile.TemporaryDirectory(prefix="ow-run-") as scratch_name:
            scratch = Path(scratch_name)
            plugin_dir = scratch / "plugin"
            plugin_dir.mkdir()
            shutil.copy2(GUEST_PLUGIN_DIR / f"{PLUGIN_MODULE}.py", plugin_dir)
            write_distributions(plugin_dir, self.distributions)
            home = scratch / "home"
            home.mkdir()
            events_path = scratch / "events.jsonl"
            order_path = scratch / "order.txt"
            if requested is not None:
                order_path.write_text(order_file_text(requested), encoding="utf-8")
            if self.scratch_copy:
                project = _writable_copy(project, scratch / "project")
            spec_path = scratch / "intervention.json"
            state_path = scratch / "state.json"
            if intervention is not None:
                if intervention.state is not None:
                    intervention.state.write(state_path)
                spec = intervention.spec(str(state_path))
                spec_path.write_text(json.dumps(spec), encoding="utf-8")
            observe_path = scratch / "observe.json"
            if observe is not None:
                observe_path.write_text(observe_spec_text(observe), encoding="utf-8")

            # Anchor a relative interpreter path to the caller, not to the project the child
            # starts in. abspath, not realpath: a venv's python is a symlink, and following it
            # would launch the base interpreter without the venv's packages.
            argv = pytest_argv(
                os.path.abspath(self.python),
                rootdir=str(project),
                events_path=str(events_path),
                order_path=None if requested is None else str(order_path),
                paths=collection_paths(requested) if requested is not None else paths,
                disabled_plugins=self.disabled_plugins,
                collect_only=requested is None,
                bare_command_line=self.bare_command_line,
                intervention_path=None if intervention is None else str(spec_path),
                observe_path=None if observe is None else str(observe_path),
            )
            env = self._env(plugin_dir, home, project)
            result = execute(argv, cwd=project, env=env, timeout_s=self.timeout_s)
            events, stream_error = read_events(events_path)
            captured = None
            if intervention is not None and intervention.mode == "capture":
                captured = HandleState.read(state_path)
        return GuestSession(result, events, stream_error, captured=captured)

    def _env(self, plugin_dir: Path, home: Path, project: Path) -> dict[str, str]:
        """A fixed environment: nothing is inherited from the host process."""
        return {
            "PATH": SAFE_PATH,
            "HOME": str(home),
            "LC_ALL": "C",
            "PYTHONHASHSEED": self.hash_seed,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": import_path(str(plugin_dir), str(project), self.source_roots),
            **self.project_environment,
        }


def _writable_copy(project: Path, destination: Path) -> Path:
    """Copy ``project`` without following symlinks and make every copied file writable.

    The copy is returned resolved, as the project is: pytest names nodes relative
    to the real root, and a temporary directory may sit behind a symlink.
    """
    shutil.copytree(project, destination, symlinks=True)
    for path in [destination, *destination.rglob("*")]:
        if not path.is_symlink():
            path.chmod(path.stat().st_mode | stat.S_IWUSR)
    return destination.resolve(strict=True)
