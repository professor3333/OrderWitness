"""The guests' seccomp profile: the engine's default, less the syscalls a replay has no use for.

The upstream profile is moby's ``profiles/seccomp/default.json`` (Apache-2.0), kept verbatim
in ``images/seccomp/`` and pinned by digest. The profile the runner passes is derived from it
here, and a test checks that the shipped file is exactly that derivation (ADR 0046).

Usage: ``python -m orderwitness.sandbox.seccomp UPSTREAM OUTPUT`` writes the derived profile.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

PROFILE = Path(__file__).resolve().parent / "guest-seccomp.json"
PROFILE_SHA256 = "8d5819f2cd3a1008dc0c8bd161a05c8a88c45fec8c9324f9521d0e7b307d9dcd"
"""The shipped profile, so an installed copy that was changed is found (ADR 0048)."""
UPSTREAM = "moby/moby vendor/github.com/moby/profiles/seccomp/default.json at docker-v29.8.2"
UPSTREAM_SHA256 = "536529b665dd0972c37bfb569f5d4ac8a53592e7b00752bc39ff063ca9864c74"

DENIED = (
    # another process's memory and execution; allowed by the default on any kernel from 4.8
    "ptrace",
    "process_vm_readv",
    "process_vm_writev",
    # the kernel's native asynchronous I/O, which neither CPython nor any locked package uses
    "io_setup",
    "io_submit",
    "io_getevents",
    "io_pgetevents",
    "io_pgetevents_time64",
    "io_destroy",
    "io_cancel",
    # splicing user memory into a pipe; no CPython binding
    "vmsplice",
    # deprecated, and emulated by the kernel since Linux 3.16
    "remap_file_pages",
    # half of a pair, or a mark with nothing to attach to, whose other half needs a capability
    "name_to_handle_at",
    "fanotify_mark",
)
"""Removed from every rule that allows them, so each is refused with the default's EPERM."""


def derive(upstream: dict[str, Any]) -> dict[str, Any]:
    """``upstream`` with every name in ``DENIED`` removed, and rules left with no names dropped."""
    allowed = {
        name
        for rule in upstream["syscalls"]
        if rule["action"] == "SCMP_ACT_ALLOW"
        for name in rule["names"]
    }
    missing = sorted(set(DENIED) - allowed)
    if missing:
        raise ValueError(f"the upstream profile does not allow {', '.join(missing)}")
    rules = []
    for rule in upstream["syscalls"]:
        names = [name for name in rule["names"] if name not in DENIED]
        if names:
            rules.append({**rule, "names": names})
    return {**upstream, "syscalls": rules}


def render(profile: dict[str, Any]) -> str:
    return json.dumps(profile, indent="\t") + "\n"


def allowed(profile: dict[str, Any]) -> set[str]:
    """Every syscall some rule of ``profile`` allows, under any condition."""
    return {
        name
        for rule in profile["syscalls"]
        if rule["action"] == "SCMP_ACT_ALLOW"
        for name in rule["names"]
    }


def main(argv: list[str]) -> int:
    upstream_path, output = Path(argv[1]), Path(argv[2])
    data = upstream_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != UPSTREAM_SHA256:
        print(f"{upstream_path} is not the pinned upstream profile", file=sys.stderr)
        return 1
    output.write_text(render(derive(json.loads(data))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
