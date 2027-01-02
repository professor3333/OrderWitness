"""A stand-in for Lima and for the engine inside its VMs, for the disposable VM's tests."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from orderwitness.sandbox.vm import Machines

ROOTLESS = '29.10.2\t6.12.0\t["name=seccomp,profile=builtin","name=rootless"]'
ROOTFUL = '29.10.2\t6.12.0\t["name=seccomp,profile=builtin"]'
SHARES = "shares read-only"
SEALED = "sudo refused\negress refused\ndeadline active"


class Host:
    """Lima and the VM's engine: each VM is a directory, and every call is kept in order."""

    def __init__(
        self,
        *,
        shares: str = SHARES,
        seal: str = SEALED,
        engine: str = ROOTLESS,
        fails: str | None = None,
        log: str | None = None,
    ) -> None:
        self.shares = shares
        self.seal = seal
        self.engine = engine
        self.fails = fails
        self.log = log
        self.calls: list[str] = []
        self.argvs: list[list[str]] = []

    def __call__(
        self, argv: Sequence[str], timeout_s: float, environment: Mapping[str, str]
    ) -> tuple[int, str]:
        assert timeout_s > 0
        self.argvs.append(list(argv))
        words = [word for word in argv[1:] if not word.startswith("-")]
        step = self._step(argv[0], words)
        self.calls.append(step)
        if step == self.fails:
            if step == "start" and self.log is not None:
                name = next((a.removeprefix("--name=") for a in argv if "--name=" in a), words[-1])
                instance = Path(environment["LIMA_HOME"]) / name
                instance.mkdir(exist_ok=True)
                (instance / "ha.stderr.log").write_text(self.log)
            return 1, f"{step} went wrong"
        if argv[0] == "docker":
            assert environment["DOCKER_HOST"].startswith("unix://")
            return 0, self.engine if step == "docker info" else ""
        if argv[1] == "--version":
            return 0, "limactl version 2.3.2"
        lima = Path(environment["LIMA_HOME"])
        if step == "start":
            name = next((a.removeprefix("--name=") for a in argv if "--name=" in a), words[-1])
            (lima / name).mkdir(exist_ok=True)
        elif step == "clone":
            (lima / words[2]).mkdir()
        elif step == "delete":
            shutil.rmtree(lima / words[1])
        return 0, {"seal": self.shares, "check": self.seal}.get(step, "")

    @staticmethod
    def _step(program: str, words: list[str]) -> str:
        if program == "docker":
            return f"docker {words[0]}"
        if "/usr/local/sbin/ow-seal" in words:
            return "seal"
        if "/usr/local/bin/ow-seal-check" in words:
            return "check"
        return words[0] if words else "version"


def machines(tmp_path: Path, host: Host) -> Machines:
    return Machines(home=tmp_path / "vm", run=host)


def built(tmp_path: Path) -> Path:
    """A home whose base was built."""
    machines(tmp_path, Host()).build()
    return tmp_path / "vm"


def python(code: str) -> list[str]:
    return [sys.executable, "-c", code]
