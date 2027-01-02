"""Run an exact node order inside a disposable, locked-down container.

Each run gets a fresh container from a locally built image (runs never pull):

* no network, a read-only root filesystem and a size-limited ``/tmp``;
* the project mounted read-only, the recorder and order file mounted read-only,
  and an output directory holding only the files the recorder writes, each capped;
* a fixed unprivileged user, every Linux capability dropped, ``no-new-privileges``
  and the engine's default seccomp profile less fourteen syscalls (ADR 0046);
* CPU, memory (no swap) and process-count limits;
* only explicitly listed environment variables;
* the container is created before the timed run starts, so on timeout it is
  always found and killed by name, and it is always removed.

The host environment is passed to the ``docker`` client only, never into the
container. A container shares the kernel of the machine that runs it, so this
boundary is meant for reviewed repositories inside a disposable VM.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import tempfile
import time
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
from orderwitness.sandbox import seccomp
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
from orderwitness.sandbox.process import Execution, execute
from orderwitness.sandbox.receipt import CollectionResult, RunReceipt

DEFAULT_TIMEOUT_S = 15.0
GUEST_UID = 10001
RUN_LABEL = "org.orderwitness.run"
PROJECT_DIR = "/workspace/project"
INPUT_DIR = "/ow/in"
OUTPUT_DIR = "/ow/out"
EVENTS_FILE = "events.jsonl"
STATE_FILE = "state.json"
SCRIPT_FILE = "script.py"
SCRIPT_OUTPUT = "output.json"
GUEST_TMP = "/tmp"  # noqa: S108 - a private, size-limited tmpfs inside the container
SCRATCH_PROJECT = f"{GUEST_TMP}/project"
SCRATCH_PROLOGUE = (
    f"cp -R {PROJECT_DIR} {SCRATCH_PROJECT} && chmod -R u+w {SCRATCH_PROJECT} "
    f'&& cd {SCRATCH_PROJECT} && unset PWD OLDPWD && exec "$@"'
)
"""Copy the read-only source into the bounded tmpfs, make the copy writable, then run there."""
_NEVER_STARTED = "0001-01-01T00:00:00Z"
_FOREIGN_IMAGE = re.compile(r"\bexec \S+(?: failed)?: exec format error\b", re.IGNORECASE)
"""How the container's init, or the engine, reports a program built for another processor."""
_CLIENT_TIMEOUT_S = 60.0
_REMOVAL_TIMEOUT_S = 30.0
_REMOVAL_POLL_S = 0.1


class ContainerRunnerError(RuntimeError):
    """The container engine could not run the replay; this is infrastructure, not evidence."""


@dataclass(frozen=True)
class ContainerLimits:
    cpus: float = 2.0
    memory_mib: int = 1536
    pids: int = 128
    scratch_mib: int = 512


@dataclass(frozen=True)
class ContainerRunner:
    """Isolated runner backed by a container engine with a ``docker``-compatible CLI."""

    image: str
    timeout_s: float = DEFAULT_TIMEOUT_S
    hash_seed: str = "0"
    disabled_plugins: tuple[str, ...] = ()
    python: str = "python"
    limits: ContainerLimits = field(default_factory=ContainerLimits)
    docker: str = "docker"
    project_environment: Mapping[str, str] = field(default_factory=dict)
    scratch_copy: bool = False
    """Run in a writable copy of the source inside the scratch tmpfs; the mount stays read-only."""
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
    def for_config(cls, image: str, config: RunnerConfig, *, python: str = "python") -> Self:
        """A runner that replays as the incident's configuration says."""
        return cls(
            image=image,
            hash_seed=config.hash_seed or "0",
            disabled_plugins=config.disabled_plugins,
            python=python,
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

    def run_tool(
        self,
        project: Path,
        files: Mapping[str, bytes],
        argv: Sequence[str],
        *,
        timeout_s: float,
    ) -> Execution:
        """Run another tool's command in the same boundary, as a pytest run would see the project.

        ``files`` are put in the read-only inputs, which are on ``PYTHONPATH`` in place of
        the recorder. Every pytest the tool starts gets this runner's options through
        ``PYTEST_ADDOPTS``: the same root, no cache and the same disabled plugins. Output
        is unbuffered, so a tool cut off by ``timeout_s`` still shows how far it got.
        """
        for filename in files:
            if Path(filename).name != filename or filename.startswith("."):
                raise ContainerRunnerError(f"not a plain file name: {filename!r}")
        project = project.resolve(strict=True)
        self.image_id()
        name = f"ow-run-{secrets.token_hex(8)}"
        options = ["-p", "no:cacheprovider"]
        for plugin in self.disabled_plugins:
            options += ["-p", f"no:{plugin}"]
        options.append(f"--rootdir={self._root}")
        environment = {
            **self.environment(),
            "PYTHONPATH": import_path(INPUT_DIR, self._root, self.source_roots),
            "PYTHONUNBUFFERED": "1",
            "PYTEST_ADDOPTS": shlex.join(options),
        }
        with tempfile.TemporaryDirectory(prefix="ow-tool-") as scratch_name:
            scratch = Path(scratch_name).resolve()
            inputs = scratch / "in"
            inputs.mkdir()
            outputs = guest_outputs(scratch, ())
            for filename, content in files.items():
                (inputs / filename).write_bytes(content)
            write_distributions(inputs, self.distributions)
            command = self._isolated(name, project, inputs, outputs, environment)
            if self.scratch_copy:
                command += ["/bin/sh", "-c", SCRATCH_PROLOGUE, "ow-scratch"]
            command += list(argv)
            started = False
            try:
                self._create(command)
                result = execute(
                    [self.docker, "start", "--attach", name],
                    cwd=scratch,
                    env=os.environ,
                    timeout_s=timeout_s,
                    on_timeout=lambda: self._kill(name),
                )
                started = self._started(name)
            finally:
                self._remove(name)
                outputs.chmod(0o700)
        check_ran(started, result)
        return result

    def run_script(self, script: bytes, *, timeout_s: float, max_bytes: int) -> bytes:
        """Run a standard-library ``script`` in the image and return the one file it writes.

        The script runs as ``python -I SCRIPT OUTPUT`` in the replay boundary, with an empty
        project directory. ``OUTPUT`` is the only file it can write to the host, and a script
        that fails, runs too long or writes more than ``max_bytes`` is an error.
        """
        self.image_id()
        name = f"ow-run-{secrets.token_hex(8)}"
        with tempfile.TemporaryDirectory(prefix="ow-script-") as scratch_name:
            scratch = Path(scratch_name).resolve()
            project, inputs = scratch / "project", scratch / "in"
            project.mkdir()
            inputs.mkdir()
            (inputs / SCRIPT_FILE).write_bytes(script)
            outputs = guest_outputs(scratch, (SCRIPT_OUTPUT,))
            command = self._isolated(name, project, inputs, outputs, self.environment())
            command += [
                "python",
                "-I",
                f"{INPUT_DIR}/{SCRIPT_FILE}",
                f"{OUTPUT_DIR}/{SCRIPT_OUTPUT}",
            ]
            started = False
            try:
                self._create(command)
                result = execute(
                    [self.docker, "start", "--attach", name],
                    cwd=scratch,
                    env=os.environ,
                    timeout_s=timeout_s,
                    on_timeout=lambda: self._kill(name),
                )
                started = self._started(name)
            finally:
                self._remove(name)
                outputs.chmod(0o700)
            written = outputs / SCRIPT_OUTPUT
            size = written.stat().st_size
            if not started or result.timed_out or result.exit_code != 0:
                ended = "timed out" if result.timed_out else f"exited with {result.exit_code}"
                raise ContainerRunnerError(f"the script {ended}:\n{result.output_tail}")
            if size == 0 or size > max_bytes:
                raise ContainerRunnerError(f"the script wrote {size} bytes, not 1 to {max_bytes}")
            return written.read_bytes()

    def _session(
        self,
        project: Path,
        requested: tuple[str, ...] | None,
        paths: tuple[str, ...],
        intervention: Intervention | None = None,
        observe: str | None = None,
    ) -> GuestSession:
        project = project.resolve(strict=True)
        image_id = self.image_id()
        name = f"ow-run-{secrets.token_hex(8)}"

        with tempfile.TemporaryDirectory(prefix="ow-run-") as scratch_name:
            scratch = Path(scratch_name).resolve()
            inputs = scratch / "in"
            (inputs / "plugin").mkdir(parents=True)
            shutil.copy2(GUEST_PLUGIN_DIR / f"{PLUGIN_MODULE}.py", inputs / "plugin")
            write_distributions(inputs / "plugin", self.distributions)
            if requested is not None:
                (inputs / "order.txt").write_text(order_file_text(requested), encoding="utf-8")
            capture = intervention is not None and intervention.mode == "capture"
            outputs = guest_outputs(
                scratch, (EVENTS_FILE, STATE_FILE) if capture else (EVENTS_FILE,)
            )
            if intervention is not None:
                # A transfer reads its state from the read-only inputs; a capture writes to outputs.
                if intervention.state is not None:
                    intervention.state.write(inputs / "state.json")
                guest_state = f"{OUTPUT_DIR}/{STATE_FILE}" if capture else f"{INPUT_DIR}/state.json"
                spec = json.dumps(intervention.spec(guest_state))
                (inputs / "intervention.json").write_text(spec, encoding="utf-8")
            if observe is not None:
                (inputs / "observe.json").write_text(observe_spec_text(observe), encoding="utf-8")

            argv = self.command(
                name,
                project,
                inputs,
                outputs,
                requested,
                paths=paths,
                intervention=intervention is not None,
                observe=observe is not None,
            )
            started = False
            try:
                # Create first, with its own bounded client call: once the timed run
                # begins the engine already knows the container, so a timeout can
                # never race its creation and leave an orphan behind.
                self._create(argv)
                result = execute(
                    [self.docker, "start", "--attach", name],
                    cwd=scratch,
                    env=os.environ,
                    timeout_s=self.timeout_s,
                    on_timeout=lambda: self._kill(name),
                )
                started = self._started(name)
            finally:
                self._remove(name)
                outputs.chmod(0o700)
            events, stream_error = read_events(outputs / EVENTS_FILE)
            captured = HandleState.read(outputs / STATE_FILE) if capture else None

        if not events:
            check_ran(started, result)
        return GuestSession(result, events, stream_error, image=image_id, captured=captured)

    def image_id(self) -> str:
        """Content-addressed ID of the local image. Replays never pull."""
        completed = self._client("image", "inspect", "--format", "{{.Id}}", self.image)
        if completed.returncode != 0 or not completed.stdout.strip():
            raise ContainerRunnerError(
                f"image {self.image!r} is not available locally; build it first"
            )
        return completed.stdout.strip()

    def command(
        self,
        name: str,
        project: Path,
        inputs: Path,
        outputs: Path,
        requested: Sequence[str] | None,
        *,
        paths: Sequence[str] = (),
        intervention: bool = False,
        observe: bool = False,
    ) -> list[str]:
        """The engine command that creates the container; ``requested=None`` collects ``paths``.

        There is no ``--rm``: the runner removes every container itself, after it
        has read whether the container ever started.
        """
        argv = self._isolated(name, project, inputs, outputs, self.environment())
        if self.scratch_copy:
            argv += ["/bin/sh", "-c", SCRATCH_PROLOGUE, "ow-scratch"]
        argv += pytest_argv(
            self.python,
            rootdir=self._root,
            events_path=f"{OUTPUT_DIR}/{EVENTS_FILE}",
            order_path=None if requested is None else f"{INPUT_DIR}/order.txt",
            paths=collection_paths(requested) if requested is not None else paths,
            disabled_plugins=self.disabled_plugins,
            collect_only=requested is None,
            bare_command_line=self.bare_command_line,
            intervention_path=f"{INPUT_DIR}/intervention.json" if intervention else None,
            observe_path=f"{INPUT_DIR}/observe.json" if observe else None,
        )
        return argv

    def _isolated(
        self,
        name: str,
        project: Path,
        inputs: Path,
        outputs: Path,
        environment: Mapping[str, str],
    ) -> list[str]:
        """The engine command up to the image: every limit, mount and variable of a run."""
        for path in (project, inputs, outputs):
            if any(ch in str(path) for ch in ",\n\r"):
                raise ContainerRunnerError(f"path cannot be mounted safely: {str(path)!r}")
        limits = self.limits
        argv = [
            self.docker,
            "create",
            "--pull=never",
            f"--name={name}",
            f"--label={RUN_LABEL}=1",
            "--network=none",
            "--read-only",
            f"--tmpfs={GUEST_TMP}:rw,nosuid,nodev,size={limits.scratch_mib}m",
            f"--ulimit=fsize={limits.scratch_mib * 1024 * 1024}",
            f"--mount=type=bind,src={project},dst={PROJECT_DIR},readonly",
            f"--mount=type=bind,src={inputs},dst={INPUT_DIR},readonly",
            f"--mount=type=bind,src={outputs},dst={OUTPUT_DIR}",
            f"--workdir={PROJECT_DIR}",
            f"--user={GUEST_UID}:{GUEST_UID}",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            f"--security-opt=seccomp={seccomp.PROFILE}",
            f"--pids-limit={limits.pids}",
            f"--memory={limits.memory_mib}m",
            f"--memory-swap={limits.memory_mib}m",
            f"--cpus={limits.cpus}",
            "--init",
        ]
        argv += [f"--env={key}={value}" for key, value in sorted(environment.items())]
        argv.append(self.image)
        return argv

    @property
    def _root(self) -> str:
        """Where the tests run inside the container: the source mount, or its scratch copy."""
        return SCRATCH_PROJECT if self.scratch_copy else PROJECT_DIR

    def environment(self) -> dict[str, str]:
        """The complete environment set inside the container, on top of the image's own."""
        return {
            "HOME": GUEST_TMP,
            "LC_ALL": "C",
            "PYTHONHASHSEED": self.hash_seed,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": import_path(f"{INPUT_DIR}/plugin", self._root, self.source_roots),
            **self.project_environment,
        }

    def _create(self, argv: list[str]) -> None:
        created = self._client(*argv[1:])
        if created.returncode != 0:
            detail = (created.stderr or created.stdout).strip()[-2000:]
            raise ContainerRunnerError(f"the container could not be created:\n{detail}")

    def _started(self, name: str) -> bool:
        """Whether the engine ever started the container; a failed start leaves no start time."""
        state = self._client("container", "inspect", "--format", "{{.State.StartedAt}}", name)
        return state.returncode == 0 and state.stdout.strip() not in ("", _NEVER_STARTED)

    def _remove(self, name: str) -> None:
        """Remove the container and return only once the engine no longer knows it.

        The engine may still be stopping or removing the container when
        ``rm --force`` returns, for example right after a timeout killed it. Poll
        until the container is gone, retrying removal meanwhile.
        """
        deadline = time.monotonic() + _REMOVAL_TIMEOUT_S
        while True:
            self._client("rm", "--force", name)
            if not self._exists(name):
                return
            if time.monotonic() >= deadline:
                raise ContainerRunnerError(f"container {name} was not removed")
            time.sleep(_REMOVAL_POLL_S)

    def _exists(self, name: str) -> bool:
        return self._client("container", "inspect", "--format", "{{.Id}}", name).returncode == 0

    def _kill(self, name: str) -> None:
        """Stop every process in the container; killing the client alone would not."""
        self._client("kill", name)

    def _client(self, *args: str) -> subprocess.CompletedProcess[str]:
        """Run one engine command; an engine that stops answering is infrastructure."""
        try:
            return subprocess.run(  # noqa: S603 - fixed client arguments
                [self.docker, *args],
                capture_output=True,
                text=True,
                timeout=_CLIENT_TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise ContainerRunnerError(
                f"the container engine did not answer '{args[0]}' within {_CLIENT_TIMEOUT_S:.0f} s"
            ) from error


def engine_version(docker: str = "docker", timeout_s: float = 20.0) -> str | None:
    """The container engine's server version, or None when it does not answer in time."""
    try:
        result = subprocess.run(  # noqa: S603 - fixed engine arguments
            [docker, "version", "--format", "{{.Server.Version}}"],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() or None


def check_ran(started: bool, result: Execution) -> None:
    """Refuse a run in which no program of the image ran: the machine failed, not the tests."""
    if not started:
        raise ContainerRunnerError(f"the container could not start:\n{result.output_tail}")
    if _FOREIGN_IMAGE.search(result.output_tail):
        raise ContainerRunnerError(
            "this engine cannot run the image, which is built for another processor:\n"
            f"{result.output_tail}"
        )


def guest_outputs(scratch: Path, names: Sequence[str]) -> Path:
    """The output directory: the named files, empty and writable, in a directory that is not.

    The guest cannot add a file, and the file size limit caps each of these at the scratch
    size, so what a run writes to the host is bounded. The guest user is not the host user
    on Linux, so the files are writable by anyone; the scratch around them stays private.
    """
    outputs = scratch / "out"
    outputs.mkdir()
    for name in names:
        path = outputs / name
        path.touch()
        path.chmod(0o666)
    outputs.chmod(0o555)
    return outputs
