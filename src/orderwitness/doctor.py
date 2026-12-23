"""``ow doctor``: whether this machine can run jobs, and what a guest gets inside the boundary.

Each check is ``ok``, ``warn`` or ``fail`` (ADR 0048). A warning names a known gap or a machine
below the blueprint's minimum; only a failure fails the command. The canary runs in an image
through the runner's own ``run_script``, so it sees what a replay's tests would see.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

from orderwitness import __version__
from orderwitness.models.base import StrictModel
from orderwitness.providers.pins import PINS, LocalModelPin, WeightsError, verify_weights
from orderwitness.sandbox import seccomp
from orderwitness.sandbox.container import GUEST_UID, ContainerLimits, ContainerRunner

CANARY = Path(__file__).resolve().parent / "sandbox" / "guest" / "ow_canary.py"
ENGINE_TIMEOUT_S = 20.0
CANARY_TIMEOUT_S = 60.0
CANARY_MAX_BYTES = 1 << 16
LLAMA_TIMEOUT_S = 20.0
LIMITS = ContainerLimits()
MIN_MEMORY_BYTES = 16 << 30
MIN_FREE_DISK_BYTES = 25 << 30
"""The blueprint's minimum configuration: 16 GiB of memory and 25 GiB of free disk."""

TIMED_OUT = -1
NOT_RUN = 127
Run = Callable[[Sequence[str], float], tuple[int, str]]
"""Run a command for at most so many seconds: its exit status and output.

The status is TIMED_OUT when it ran too long, and NOT_RUN, with the reason, when it could not
be started.
"""
Canary = Callable[[str], bytes]
"""Run the canary in an image and return what it wrote."""


class Outcome(StrEnum):
    OK = "ok"
    WARN = "warn"
    FAIL = "fail"


class Check(StrictModel):
    name: str
    outcome: Outcome
    detail: str


class Diagnosis(StrictModel):
    schema_version: Literal[1] = 1
    version: str
    checks: tuple[Check, ...]

    @property
    def failed(self) -> bool:
        return any(check.outcome is Outcome.FAIL for check in self.checks)


def run_command(argv: Sequence[str], timeout_s: float) -> tuple[int, str]:
    try:
        result = subprocess.run(  # noqa: S603 - fixed arguments, no shell
            list(argv), capture_output=True, text=True, timeout=timeout_s, check=False
        )
    except subprocess.TimeoutExpired:
        return TIMED_OUT, ""
    except OSError as error:
        return NOT_RUN, error.strerror or str(error)
    return result.returncode, (result.stdout + result.stderr).strip()


def run_canary(docker: str) -> Canary:
    script = CANARY.read_bytes()

    def run(image: str) -> bytes:
        runner = ContainerRunner(image=image, docker=docker)
        return runner.run_script(script, timeout_s=CANARY_TIMEOUT_S, max_bytes=CANARY_MAX_BYTES)

    return run


def engine(docker: str, run: Run) -> tuple[list[Check], bool]:
    """Whether the engine answers, applies seccomp and runs rootless; and whether it answered."""
    code, version = run([docker, "version", "--format", "{{.Server.Version}}"], ENGINE_TIMEOUT_S)
    if code != 0 or not version:
        why = f"no answer within {ENGINE_TIMEOUT_S:.0f} s" if code == TIMED_OUT else version
        why = why or f"exit status {code}"
        return [Check(name="engine", outcome=Outcome.FAIL, detail=f"docker version: {why}")], False
    checks = [Check(name="engine", outcome=Outcome.OK, detail=f"server {version}")]
    code, info = run([docker, "info", "--format", "{{json .SecurityOptions}}"], ENGINE_TIMEOUT_S)
    try:
        options = json.loads(info) if code == 0 else None
    except json.JSONDecodeError:
        options = None
    if not isinstance(options, list):
        detail = "docker info did not list the engine's security options"
        return [*checks, Check(name="engine security", outcome=Outcome.FAIL, detail=detail)], True
    names = {str(option).split(",")[0].removeprefix("name=") for option in options}
    checks.append(
        Check(name="engine seccomp", outcome=Outcome.OK, detail="the engine applies seccomp")
        if "seccomp" in names
        else Check(
            name="engine seccomp",
            outcome=Outcome.FAIL,
            detail="the engine applies no seccomp profile, and the guests' profile needs one",
        )
    )
    checks.append(
        Check(name="engine rootless", outcome=Outcome.OK, detail="the engine runs rootless")
        if "rootless" in names
        else Check(
            name="engine rootless",
            outcome=Outcome.WARN,
            detail="the engine runs as root, a gap ADR 0002 lists",
        )
    )
    return checks, True


def profile(path: Path = seccomp.PROFILE) -> Check:
    try:
        found = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return Check(name="seccomp profile", outcome=Outcome.FAIL, detail=f"no profile at {path}")
    if found != seccomp.PROFILE_SHA256:
        detail = f"{path.name} is not the profile this build ships: its SHA-256 is {found[:12]}"
        return Check(name="seccomp profile", outcome=Outcome.FAIL, detail=detail)
    return Check(
        name="seccomp profile", outcome=Outcome.OK, detail=f"{path.name}, {found[:12]} as pinned"
    )


def expected(limits: ContainerLimits = LIMITS) -> dict[str, object]:
    """What the canary must report inside a guest the runner made."""
    return {
        "uid": GUEST_UID,
        "gid": GUEST_UID,
        "cap_eff": "0000000000000000",
        "no_new_privs": "1",
        "seccomp": "2",
        "process_vm_readv": "EPERM",
        "root_write": "EROFS",
        "project_write": "EROFS",
        "tmp_write": "written",
        "interfaces": ["lo"],
        "resolver": "refused",
        "pids_max": str(limits.pids),
        "memory_max": str(limits.memory_mib << 20),
    }


def boundary(image: str, canary: Canary) -> Check:
    name = f"boundary in {image}"
    try:
        found = json.loads(canary(image))
    except (RuntimeError, OSError, ValueError) as error:
        return Check(name=name, outcome=Outcome.FAIL, detail=f"the canary did not report: {error}")
    if not isinstance(found, dict):
        return Check(name=name, outcome=Outcome.FAIL, detail="the canary's report is not an object")
    wrong = [
        f"{key} is {found.get(key)!r}, not {value!r}"
        for key, value in expected().items()
        if found.get(key) != value
    ]
    if wrong:
        return Check(name=name, outcome=Outcome.FAIL, detail="; ".join(wrong))
    python = found.get("python", "an unknown Python")
    detail = f"Python {python}: all {len(expected())} items as the runner sets them"
    return Check(name=name, outcome=Outcome.OK, detail=detail)


def weights(
    paths: Sequence[Path], llama_server: str, run: Run, pins: dict[str, LocalModelPin] = PINS
) -> list[Check]:
    by_file = {pin.file: pin for pin in pins.values()}
    checks, builds = [], set()
    for path in paths:
        pin = by_file.get(path.name)
        if pin is None:
            detail = f"no pin names a file called {path.name}"
            checks.append(Check(name=f"weights {path.name}", outcome=Outcome.FAIL, detail=detail))
            continue
        builds.add(pin.runtime_build)
        try:
            verify_weights(path, pin)
        except WeightsError as error:
            checks.append(
                Check(name=f"weights {pin.name}", outcome=Outcome.FAIL, detail=str(error))
            )
            continue
        detail = f"{pin.gguf_bytes} bytes, SHA-256 {pin.gguf_sha256[:12]} as pinned"
        checks.append(Check(name=f"weights {pin.name}", outcome=Outcome.OK, detail=detail))
    if builds:
        checks.append(runtime(llama_server, builds, run))
    return checks


def runtime(llama_server: str, builds: set[str], run: Run) -> Check:
    wanted = ", ".join(sorted(builds))
    code, text = run([llama_server, "--version"], LLAMA_TIMEOUT_S)
    found = re.search(r"build (\d+), commit ([0-9a-f]+)", text)
    if code != 0 or found is None:
        detail = f"{llama_server} --version did not name a build; the pins need {wanted}"
        return Check(name="llama-server", outcome=Outcome.FAIL, detail=detail)
    build = f"b{found.group(1)}-{found.group(2)}"
    if build not in builds:
        detail = f"{llama_server} is {build}; the pins need {wanted}"
        return Check(name="llama-server", outcome=Outcome.FAIL, detail=detail)
    return Check(name="llama-server", outcome=Outcome.OK, detail=f"{build} as pinned")


def machine(memory_bytes: int | None, free_disk_bytes: int) -> list[Check]:
    checks = []
    if memory_bytes is None:
        checks.append(Check(name="memory", outcome=Outcome.WARN, detail="could not be read"))
    else:
        checks.append(
            Check(
                name="memory",
                outcome=Outcome.OK if memory_bytes >= MIN_MEMORY_BYTES else Outcome.WARN,
                detail=f"{_gib(memory_bytes)} GiB; the blueprint's minimum is 16 GiB",
            )
        )
    checks.append(
        Check(
            name="free disk",
            outcome=Outcome.OK if free_disk_bytes >= MIN_FREE_DISK_BYTES else Outcome.WARN,
            detail=f"{_gib(free_disk_bytes)} GiB under the home directory; the minimum is 25 GiB",
        )
    )
    return checks


def physical_memory() -> int | None:
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError):
        return None


def _gib(n: int) -> str:
    return f"{n / (1 << 30):.1f}"


@dataclass(frozen=True)
class Machine:
    """What ``diagnose`` asks of the machine; tests stand in for every part."""

    run: Run = run_command
    canary: Canary | None = None
    memory_bytes: Callable[[], int | None] = physical_memory
    free_disk_bytes: Callable[[], int] = lambda: shutil.disk_usage(Path.home()).free


def diagnose(
    *,
    docker: str = "docker",
    images: Sequence[str] = (),
    weight_files: Sequence[Path] = (),
    llama_server: str = "llama-server",
    on: Machine | None = None,
) -> Diagnosis:
    on = on or Machine()
    checks, answered = engine(docker, on.run)
    checks.append(profile())
    if images:
        if answered:
            canary = on.canary or run_canary(docker)
            checks += [boundary(image, canary) for image in images]
        else:
            detail = "not run: the engine did not answer"
            checks += [
                Check(name=f"boundary in {image}", outcome=Outcome.FAIL, detail=detail)
                for image in images
            ]
    checks += weights(weight_files, llama_server, on.run)
    checks += machine(on.memory_bytes(), on.free_disk_bytes())
    return Diagnosis(version=__version__, checks=tuple(checks))


def render(diagnosis: Diagnosis) -> list[str]:
    width = max(len(check.name) for check in diagnosis.checks)
    lines = [
        f"{check.outcome.value:<4}  {check.name:<{width}}  {check.detail}"
        for check in diagnosis.checks
    ]
    failed = sum(1 for check in diagnosis.checks if check.outcome is Outcome.FAIL)
    warned = sum(1 for check in diagnosis.checks if check.outcome is Outcome.WARN)
    lines.append(f"ow {diagnosis.version}: {failed} failed, {warned} warned")
    return lines
