"""Give one command a disposable virtual machine as its container engine (ADR 0056).

``build`` makes the base: a pinned Debian VM with a rootless engine, started once to install
it and then stopped. No project code ever runs there. ``run`` clones the base, seals the
clone, loads the guest images into it, runs one command on the host with the clone's engine
behind ``DOCKER_HOST``, and deletes the clone.

The seal comes before anything of a project's is in the VM: no network, no ``sudo``, and a
timer that powers the VM off even if this process is gone. It is checked from inside, and a
clone that fails the check never runs the command.

Each run holds a lock on its clone while it lives. The next run deletes every clone whose
lock nobody holds, so a run that was killed outright leaves nothing behind for long.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Final, Literal, NoReturn

from orderwitness.models.base import StrictModel
from orderwitness.sandbox.container import ContainerRunnerError
from orderwitness.sandbox.process import kill_group

TEMPLATE: Final = Path(__file__).resolve().with_name("guest-vm.yaml")
DEFAULT_HOME: Final = Path.home() / ".cache" / "orderwitness" / "vm"
"""Short on purpose: a VM's sockets live under it, and a socket's path may hold 104 bytes."""

BASE_PREFIX: Final = "ow-base-"
RUN_PREFIX: Final = "ow-run-"
DEFAULT_LIMIT_S: Final = 1800
DEADLINE_GRACE_S: Final = 120
"""How long past its limit a VM whose controlling process died may stay up."""

BUILD_TIMEOUT_S: Final = 1800.0
BOOT_TIMEOUT_S: Final = 240.0
LOAD_TIMEOUT_S: Final = 900.0
CLIENT_TIMEOUT_S: Final = 90.0
STOP_GRACE_S: Final = 10.0
LOG_LINES: Final = 20
LOG_WIDTH: Final = 300

SEALED: Final = {
    "shares": "read-only",
    "sudo": "refused",
    "egress": "refused",
    "deadline": "active",
}
"""What must be reported from inside a sealed clone: the first by root as it seals, the rest by
``ow-seal-check`` as the VM's own user."""

HOST_SIDE: Final = ("--set=.networkOpts.hostLoopback = false",) if sys.platform == "darwin" else ()
"""What the host itself can refuse a clone. Lima keeps its loopback services from a VM only with
Apple's framework; with QEMU the seal's firewall is what refuses them."""

_UNSAFE = frozenset(",:\"'\\{}$`")
"""Characters Lima, its templates or a mount option would read as something else."""

Run = Callable[[Sequence[str], float, Mapping[str, str]], tuple[int, str]]
"""Run a command for at most so many seconds in an environment: its exit status and output."""


class VmError(ContainerRunnerError):
    """The virtual machine could not be built, sealed or used; infrastructure, not evidence."""


class Base(StrictModel):
    """A base VM that was built, checked and stopped."""

    schema_version: Literal[1] = 1
    name: str
    template_sha256: str
    lima: str
    engine: str
    kernel: str


class VmRun(StrictModel):
    """One command run against a sealed clone: what the clone was, and how the run ended."""

    schema_version: Literal[1] = 1
    template_sha256: str
    lima: str
    engine: str
    kernel: str
    seal: dict[str, str]
    shared_directories: int
    image_archives: int
    limit_s: int
    clone_ms: int
    boot_ms: int
    seal_ms: int
    load_ms: int
    command_ms: int
    exit_status: int | None
    """The command's own status, negative for a signal; none when it was stopped at the limit."""
    stopped_at_limit: bool


def run_client(
    argv: Sequence[str], timeout_s: float, environment: Mapping[str, str]
) -> tuple[int, str]:
    try:
        result = subprocess.run(  # noqa: S603 - fixed arguments, no shell
            list(argv),
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout_s,
            check=False,
            env=dict(environment),
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as error:
        raise VmError(f"{_name(argv)} did not finish within {timeout_s:.0f} s") from error
    except OSError as error:
        raise VmError(f"{argv[0]} could not be run: {error.strerror or error}") from error
    return result.returncode, (result.stdout + result.stderr).strip()


@dataclass(frozen=True)
class Machines:
    """The base and its clones, in one private directory."""

    home: Path = DEFAULT_HOME
    limactl: str = "limactl"
    docker: str = "docker"
    template: Path = TEMPLATE
    run: Run = run_client

    @property
    def lima_home(self) -> Path:
        return self.home / "lima"

    def template_digest(self) -> str:
        return hashlib.sha256(self.template.read_bytes()).hexdigest()

    def base_name(self) -> str:
        return f"{BASE_PREFIX}{self.template_digest()[:12]}"

    def socket(self, name: str) -> Path:
        return self.lima_home / name / "sock" / "docker.sock"

    def base(self) -> Base | None:
        """The base this build's template names, if it was built to the end."""
        record = self._record(self.base_name())
        if not record.is_file() or not (self.lima_home / self.base_name()).is_dir():
            return None
        try:
            return Base.model_validate_json(record.read_bytes())
        except ValueError as error:
            raise VmError(f"the base's record is unreadable; rebuild it: {error}") from error

    def build(self) -> Base:
        """Build the base unless it exists, and delete the bases it replaces.

        A build that does not finish leaves no base of its own and deletes no other.
        """
        self._prepare()
        with self._lock("build") as held:
            if not held:
                raise VmError("another ow vm-build is running")
            if (found := self.base()) is not None:
                return found
            name = self.base_name()
            version = self.lima_version()
            self._record(name).unlink(missing_ok=True)
            self._delete(name)
            try:
                minutes = f"{int(BUILD_TIMEOUT_S // 60)}m"
                self._start(
                    name,
                    f"--name={name}",
                    f"--timeout={minutes}",
                    str(self.template),
                    timeout_s=BUILD_TIMEOUT_S + 60,
                )
                engine, kernel = self._rootless_engine(name)
                self._lima("stop", name, timeout_s=BOOT_TIMEOUT_S)
            except BaseException:
                with contextlib.suppress(VmError):
                    self._delete(name)
                raise
            base = Base(
                name=name,
                template_sha256=self.template_digest(),
                lima=version,
                engine=engine,
                kernel=kernel,
            )
            text = json.dumps(base.model_dump(mode="json"), indent=2) + "\n"
            partial = self._record(name).with_suffix(".partial")
            partial.write_text(text, encoding="utf-8")
            partial.replace(self._record(name))
            for old in _entries(self.lima_home):
                if old.name.startswith(BASE_PREFIX) and old.name != name:
                    self._record(old.name).unlink(missing_ok=True)
                    self._delete(old.name)
            return base

    def execute(
        self,
        command: Sequence[str],
        *,
        shares: Sequence[Path] = (),
        images: Sequence[Path] = (),
        limit_s: int = DEFAULT_LIMIT_S,
        environment: Mapping[str, str] | None = None,
        say: Callable[[str], None] = lambda line: None,
    ) -> VmRun:
        """Run ``command`` on the host with a fresh sealed clone as its container engine."""
        directories = checked_shares(shares)
        base = self.base()
        if base is None:
            raise VmError("there is no base VM for this version yet; build it with ow vm-build")
        self._prepare()
        for name in self.remove_abandoned():
            say(f"removed {name}, left by a run that was killed")
        name = f"{RUN_PREFIX}{secrets.token_hex(6)}"
        with self._lock(name) as held, _ended_as_interrupt():
            if not held:  # pragma: no cover - the name is random and new
                raise VmError(f"{name} is already in use")
            scratch = self._scratch(name)
            scratch.mkdir(mode=0o700)
            try:
                return self._in_clone(
                    name, base, command, directories, scratch, images, limit_s, environment, say
                )
            finally:
                self._discard(name)

    def _in_clone(
        self,
        name: str,
        base: Base,
        command: Sequence[str],
        directories: Sequence[Path],
        scratch: Path,
        images: Sequence[Path],
        limit_s: int,
        environment: Mapping[str, str] | None,
        say: Callable[[str], None],
    ) -> VmRun:
        clock = _Clock()
        mounts = [f"--mount-only={directory}" for directory in directories]
        mounts.append(f"--mount-only={scratch}:w")
        self._lima("clone", base.name, name, *mounts, *HOST_SIDE, timeout_s=BOOT_TIMEOUT_S)
        clone_ms = clock.lap()
        self._start(name, name, timeout_s=BOOT_TIMEOUT_S)
        boot_ms = clock.lap()
        seal = self._seal(name, limit_s + DEADLINE_GRACE_S)
        engine, kernel = self._rootless_engine(name)
        seal_ms = clock.lap()
        say(f"{name}: sealed; rootless engine {engine}, kernel {kernel}")
        for archive in images:
            self._docker(name, "load", "--quiet", f"--input={archive}", timeout_s=LOAD_TIMEOUT_S)
        load_ms = clock.lap()
        outer = os.environ if environment is None else environment
        status, stopped = supervise(
            command, engine_environment(outer, self.socket(name), scratch), limit_s
        )
        return VmRun(
            template_sha256=base.template_sha256,
            lima=base.lima,
            engine=engine,
            kernel=kernel,
            seal=seal,
            shared_directories=len(directories),
            image_archives=len(images),
            limit_s=limit_s,
            clone_ms=clone_ms,
            boot_ms=boot_ms,
            seal_ms=seal_ms,
            load_ms=load_ms,
            command_ms=clock.lap(),
            exit_status=status,
            stopped_at_limit=stopped,
        )

    def remove_abandoned(self) -> list[str]:
        """Delete every clone whose run is gone, told by the lock a live run holds."""
        found = {path.name for path in _entries(self.lima_home)}
        found |= {path.name for path in _entries(self.home / "scratch")}
        removed = []
        for name in sorted(name for name in found if name.startswith(RUN_PREFIX)):
            with self._lock(name) as held:
                if held:
                    self._discard(name)
                    removed.append(name)
        return removed

    def lima_version(self) -> str:
        code, text = self.run([self.limactl, "--version"], CLIENT_TIMEOUT_S, self._environment())
        if code != 0 or not text:
            raise VmError(f"{self.limactl} --version failed: {text[-500:] or code}")
        return text.splitlines()[0].removeprefix("limactl version ").strip()

    def _seal(self, name: str, deadline_s: int) -> dict[str, str]:
        """Seal the clone, then ask it, as its own user, what is left."""
        sealing = self._shell(name, "sudo", "/usr/local/sbin/ow-seal", str(deadline_s))
        checking = self._shell(name, "/usr/local/bin/ow-seal-check")
        found: dict[str, str] = {}
        for line in [*sealing.splitlines(), *checking.splitlines()]:
            key, _, value = line.strip().partition(" ")
            if key in SEALED:
                found[key] = value
        wrong = [
            f"{key} is {found.get(key, 'not reported')}, not {value}"
            for key, value in SEALED.items()
            if found.get(key) != value
        ]
        if wrong:
            raise VmError(f"the clone is not sealed: {'; '.join(wrong)}")
        return found

    def _rootless_engine(self, name: str) -> tuple[str, str]:
        """The engine's version and kernel, once it says that it runs rootless."""
        shown = self._docker(
            name,
            "info",
            "--format",
            "{{.ServerVersion}}\t{{.KernelVersion}}\t{{json .SecurityOptions}}",
        )
        try:
            version, kernel, options = shown.splitlines()[0].split("\t")
            rootless = "name=rootless" in json.loads(options)
        except (IndexError, ValueError) as error:
            raise VmError(f"the VM's engine gave an unreadable answer: {shown[-500:]}") from error
        if not rootless:
            raise VmError("the VM's engine does not run rootless")
        return version, kernel

    def _start(self, name: str, *args: str, timeout_s: float) -> None:
        """Start a VM. If it fails, quote Lima's own log, which is deleted with the VM."""
        try:
            self._lima("start", *args, timeout_s=timeout_s)
        except VmError as error:
            log = self.lima_home / name / "ha.stderr.log"
            if not log.is_file():
                raise
            said = _messages(log.read_text(encoding="utf-8", errors="replace").splitlines())
            raise VmError("\n  ".join([str(error), "Lima's log ends with:", *said])) from error

    def _shell(self, name: str, *command: str) -> str:
        return self._lima("shell", "--workdir=/", name, *command, timeout_s=CLIENT_TIMEOUT_S)

    def _lima(self, command: str, *args: str, timeout_s: float) -> str:
        argv = [self.limactl, "--tty=false", "--log-level=warn", command, *args]
        code, text = self.run(argv, timeout_s, self._environment())
        if code != 0:
            raise VmError(f"limactl {command} failed: {text[-1500:] or f'exit status {code}'}")
        return text

    def _docker(self, name: str, *args: str, timeout_s: float = CLIENT_TIMEOUT_S) -> str:
        environment = engine_environment(os.environ, self.socket(name), None)
        code, text = self.run([self.docker, *args], timeout_s, environment)
        if code != 0:
            raise VmError(f"docker {args[0]} failed in the VM: {text[-1500:] or code}")
        return text

    def _delete(self, name: str) -> None:
        if (self.lima_home / name).exists():
            self._lima("delete", "--force", name, timeout_s=CLIENT_TIMEOUT_S)

    def _discard(self, name: str) -> None:
        """Delete a clone and its scratch directory, even if one of the two fails."""
        try:
            self._delete(name)
        finally:
            _remove_tree(self._scratch(name))
            self._lock_file(name).unlink(missing_ok=True)

    def _environment(self) -> dict[str, str]:
        return {**os.environ, "LIMA_HOME": str(self.lima_home)}

    def _prepare(self) -> None:
        for directory in (self.home, self.lima_home, *(self.home / n for n in _PRIVATE)):
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.home.chmod(0o700)

    def _record(self, name: str) -> Path:
        return self.home / "bases" / f"{name}.json"

    def _scratch(self, name: str) -> Path:
        return self.home / "scratch" / name

    def _lock_file(self, name: str) -> Path:
        return self.home / "locks" / f"{name}.lock"

    @contextmanager
    def _lock(self, name: str) -> Iterator[bool]:
        """Hold ``name``'s lock, or yield False if a live process has it.

        The kernel drops the lock with the process, however it ends.
        """
        with self._lock_file(name).open("a") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            yield True


_PRIVATE: Final = ("bases", "locks", "scratch")


def checked_shares(shares: Sequence[Path]) -> tuple[Path, ...]:
    """Each directory resolved, as the runner resolves a project, and safe to share."""
    resolved = tuple(dict.fromkeys(share.resolve() for share in shares))
    for directory in resolved:
        if not directory.is_dir():
            raise ValueError(f"not a directory: {directory}")
        text = str(directory)
        if _UNSAFE & set(text) or not text.isprintable():
            raise ValueError(f"a path with this name cannot be shared with a VM: {text!r}")
        if directory == Path(directory.anchor) or Path.home().is_relative_to(directory):
            raise ValueError(f"{directory} holds the home directory; share the project only")
        for other in resolved:
            if other != directory and directory.is_relative_to(other):
                raise ValueError(f"{directory} is inside {other}; share one of them")
    return resolved


def engine_environment(
    outer: Mapping[str, str], socket: Path, scratch: Path | None
) -> dict[str, str]:
    """``outer`` with the VM's engine in place of any other, and the run's scratch as TMPDIR."""
    environment = {
        key: value
        for key, value in outer.items()
        if key not in ("DOCKER_CONTEXT", "DOCKER_TLS", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH")
    }
    environment["DOCKER_HOST"] = f"unix://{socket}"
    if scratch is not None:
        environment["TMPDIR"] = str(scratch)
    return environment


def supervise(
    command: Sequence[str], environment: Mapping[str, str], limit_s: float
) -> tuple[int | None, bool]:
    """Run the command in a group of its own: its exit status, and whether the limit stopped it.

    At the limit, or when this process is interrupted, the group is interrupted first, so the
    command can close its ledger and remove its containers, and killed after a grace period.
    """
    try:
        with _interruptible_child():
            process = subprocess.Popen(  # noqa: S603 - the user's own command, no shell
                list(command), env=dict(environment), start_new_session=True
            )
    except OSError as error:
        raise VmError(f"{command[0]} could not be run: {error.strerror or error}") from error
    try:
        return process.wait(timeout=limit_s), False
    except subprocess.TimeoutExpired:
        return None, True
    finally:
        if process.poll() is None:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(process.pid, signal.SIGINT)
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=STOP_GRACE_S)
        kill_group(process.pid)
        process.wait()


@contextmanager
def _interruptible_child() -> Iterator[None]:
    """Let a child started here receive SIGINT even if this process was told to ignore it.

    A shell script starts a program with ``&`` with SIGINT ignored, and a child inherits that,
    so the interrupt at the limit would do nothing. A signal that is handled here is back to its
    default in the child.
    """
    ignored = signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    if not ignored or threading.current_thread() is not threading.main_thread():
        yield
        return
    signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)


@contextmanager
def _ended_as_interrupt() -> Iterator[None]:
    """Treat SIGTERM and a closed terminal like Ctrl-C while a clone exists, so it is deleted."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def interrupt(number: int, frame: FrameType | None) -> NoReturn:
        raise KeyboardInterrupt

    previous = {
        number: signal.signal(number, interrupt) for number in (signal.SIGTERM, signal.SIGHUP)
    }
    try:
        yield
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


class _Clock:
    def __init__(self) -> None:
        self._last = time.monotonic()

    def lap(self) -> int:
        """Milliseconds since the last lap."""
        now = time.monotonic()
        elapsed, self._last = now - self._last, now
        return int(elapsed * 1000)


def _entries(directory: Path) -> list[Path]:
    return sorted(directory.iterdir()) if directory.is_dir() else []


def _remove_tree(tree: Path) -> None:
    """Remove a scratch directory; a killed run may leave directories without write permission."""
    if not tree.exists():
        return
    for parent, directories, _ in os.walk(tree):
        for name in directories:
            path = Path(parent) / name
            if not path.is_symlink():
                path.chmod(0o700)
    shutil.rmtree(tree)


def _messages(lines: Sequence[str]) -> list[str]:
    """The messages of a Lima log's last lines, which are JSON objects."""
    found = []
    for line in lines[-LOG_LINES:]:
        try:
            entry = json.loads(line)
            found.append(f"{entry['level']}: {entry['msg']}")
        except (ValueError, KeyError, TypeError):
            found.append(line)
    return [text if len(text) <= LOG_WIDTH else f"{text[:LOG_WIDTH]}…" for text in found]


def _name(argv: Sequence[str]) -> str:
    """The program and its subcommand, without paths or options."""
    words = [word for word in argv[1:] if not word.startswith("-")]
    return " ".join([Path(argv[0]).name, *words[:1]])
