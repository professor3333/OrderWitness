"""Lock the Debian packages a guest image needs under its Python environment (ADR 0055).

A lock names every archive by its path in Debian's dated snapshot archive and its SHA-256, for
each architecture. Only this step resolves anything; the image build installs exactly the files.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

LOCK_NAME = "system.lock"
SYSTEM_CONTAINERFILE = "images/guest/System.Containerfile"
ARCHITECTURES = ("amd64", "arm64")
RESOLVE_TIMEOUT_S = 900
_ARCHIVE = "https://snapshot.debian.org/archive/"
_PACKAGE = re.compile(r"[a-z0-9][a-z0-9.+-]+")
_SNAPSHOT = re.compile(r"[0-9]{8}T[0-9]{6}Z")
_PATH = re.compile(
    r"debian(?:-security)?/[0-9]{8}T[0-9]{6}Z/pool/(?:[A-Za-z0-9_+%~-][A-Za-z0-9._+%~-]*/)+"
    r"[a-z0-9][A-Za-z0-9._+%~-]*_(?:all|amd64|arm64)\.deb"
)
_DIGEST = re.compile(r"[0-9a-f]{64}")
_PRINTED = re.compile(r"'([^']+)' \S+ [0-9]+ SHA256:([0-9a-f]{64})")

_SCRIPT = """\
set -eu
. /etc/os-release
rm -f /etc/apt/sources.list.d/*
cat > /etc/apt/sources.list <<END
deb ${ARCHIVE}debian/$SNAPSHOT $VERSION_CODENAME main
deb ${ARCHIVE}debian/$SNAPSHOT $VERSION_CODENAME-updates main
deb ${ARCHIVE}debian-security/$SNAPSHOT $VERSION_CODENAME-security main
END
apt-get -qq -o Acquire::Check-Valid-Until=false -o Acquire::Retries=5 \
  -o APT::Update::Error-Mode=any update >&2
apt-get -qq -o Acquire::ForceHash=SHA256 --print-uris --no-install-recommends install "$@"
"""


class SystemLockError(ValueError):
    """Packages that cannot be locked, or a lock that is not one."""


@dataclass(frozen=True, order=True)
class Archive:
    """One ``.deb`` file: its path in the snapshot archive, and its SHA-256."""

    path: str
    sha256: str

    def __post_init__(self) -> None:
        if not _PATH.fullmatch(self.path):
            raise SystemLockError(f"not a snapshot archive path: {self.path!r}")
        if not _DIGEST.fullmatch(self.sha256):
            raise SystemLockError(f"not a SHA-256: {self.sha256!r}")


def parse_lock(text: str) -> tuple[Archive, ...]:
    """The archives a lock names; a line that is neither a comment nor an archive is refused."""
    archives = []
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) != 2:
            raise SystemLockError(f"not a lock line: {line!r}")
        archives.append(Archive(path=fields[1], sha256=fields[0]))
    if len({archive.path for archive in archives}) != len(archives):
        raise SystemLockError("an archive is named twice")
    return tuple(archives)


def parse_uris(printed: str) -> tuple[Archive, ...]:
    """The archives in the output of ``apt-get --print-uris``."""
    archives = []
    for line in printed.splitlines():
        found = _PRINTED.fullmatch(line.strip())
        if found is None or not found[1].startswith(_ARCHIVE):
            raise SystemLockError(f"not a snapshot archive with a SHA-256: {line!r}")
        archives.append(Archive(path=found[1].removeprefix(_ARCHIVE), sha256=found[2]))
    return tuple(archives)


def render_lock(
    base: str, snapshot: str, packages: Sequence[str], archives: Iterable[Archive]
) -> str:
    lines = [
        f"# Debian packages: {' '.join(packages)}",
        f"# Base: {base}",
        f"# Snapshot: {snapshot}",
        "# Written by ow-curate system-lock. Paths are under https://snapshot.debian.org/archive/.",
        *(f"{archive.sha256}  {archive.path}" for archive in sorted(set(archives))),
    ]
    return "\n".join(lines) + "\n"


def _docker(argv: Sequence[str]) -> str:
    try:
        done = subprocess.run(  # noqa: S603 - fixed engine arguments, checked names
            argv, capture_output=True, text=True, timeout=RESOLVE_TIMEOUT_S, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SystemLockError(f"could not resolve the packages: {error}") from error
    if done.returncode != 0:
        tail = " | ".join(done.stderr.strip().splitlines()[-3:])
        raise SystemLockError(f"could not resolve the packages: {tail}")
    return done.stdout


def lock_packages(
    base: str,
    snapshot: str,
    packages: Sequence[str],
    *,
    docker: str = "docker",
    run: Callable[[Sequence[str]], str] = _docker,
) -> str:
    """The lock of ``packages`` and what they need beyond ``base``, for every architecture."""
    if "@sha256:" not in base or base.startswith("-"):
        raise SystemLockError("the base image must be pinned by digest")
    if not _SNAPSHOT.fullmatch(snapshot):
        raise SystemLockError(f"not a snapshot time such as 20230801T000000Z: {snapshot!r}")
    names = sorted(set(packages))
    unnamed = [name for name in names if not _PACKAGE.fullmatch(name)]
    if unnamed or not names:
        raise SystemLockError(f"not a Debian package name: {', '.join(unnamed) or '(none)'}")
    archives: set[Archive] = set()
    for architecture in ARCHITECTURES:
        command = [docker, "run", "--rm", f"--platform=linux/{architecture}"]
        command += [f"--env=ARCHIVE={_ARCHIVE}", f"--env=SNAPSHOT={snapshot}"]
        found = parse_uris(run([*command, base, "sh", "-c", _SCRIPT, "sh", *names]))
        if not found:
            raise SystemLockError(f"the base already has every package on {architecture}")
        archives.update(found)
    return render_lock(base, snapshot, names, archives)
