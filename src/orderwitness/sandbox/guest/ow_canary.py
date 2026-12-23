"""Report, from inside a guest, what the replay boundary gives it, with the standard library only.

Usage: ``python -I ow_canary.py OUTPUT``

It runs under the image's own interpreter, which may be as old as Python 3.6, so it uses
nothing newer. Besides OUTPUT, it writes one file in /tmp and one in the working directory if
it can, and removes them. It sends no packet: it lists the network interfaces and asks the
resolver for a name. Run outside a guest, it reports a missing boundary: the negative control.
"""

import contextlib
import ctypes
import errno
import json
import os
import socket
import sys
from typing import Dict, List, Optional

CGROUP_FILES = {
    "pids_max": ("/sys/fs/cgroup/pids.max", "/sys/fs/cgroup/pids/pids.max"),
    "memory_max": ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"),
}
PROBE_NAME = "ow-canary"


class _IoVec(ctypes.Structure):
    _fields_ = [("base", ctypes.c_void_p), ("len", ctypes.c_size_t)]


def _status() -> Dict[str, str]:
    fields = {}  # type: Dict[str, str]
    try:
        with open("/proc/self/status") as handle:
            for line in handle:
                key, _, value = line.partition(":")
                fields[key.strip()] = value.strip()
    except OSError:
        pass
    return fields


def _error(error: OSError) -> str:
    return errno.errorcode.get(error.errno or 0, str(error.errno))


def _write(directory: str) -> str:
    """'written' if a file could be made in the directory, else the error's name."""
    path = os.path.join(directory, "%s-%d" % (PROBE_NAME, os.getpid()))
    try:
        with open(path, "w") as handle:
            handle.write("x")
    except OSError as error:
        return _error(error)
    with contextlib.suppress(OSError):
        os.remove(path)
    return "written"


def _interfaces() -> List[str]:
    try:
        return sorted(os.listdir("/sys/class/net"))
    except OSError:
        return [name for _, name in socket.if_nameindex()]


def _resolves() -> str:
    try:
        socket.getaddrinfo("example.com", 80)
    except socket.gaierror:
        return "refused"
    except OSError as error:
        return _error(error)
    return "resolved"


def _process_vm_readv() -> str:
    libc = ctypes.CDLL(None, use_errno=True)
    read = getattr(libc, "process_vm_readv", None)
    if read is None:
        return "unavailable"
    read.restype = ctypes.c_ssize_t
    source = ctypes.create_string_buffer(b"canary!!")
    target = ctypes.create_string_buffer(8)
    local = _IoVec(ctypes.cast(target, ctypes.c_void_p), 8)
    remote = _IoVec(ctypes.cast(source, ctypes.c_void_p), 8)
    if read(os.getpid(), ctypes.byref(local), 1, ctypes.byref(remote), 1, 0) == -1:
        return errno.errorcode.get(ctypes.get_errno(), str(ctypes.get_errno()))
    return "read"


def _cgroup(names: List[str]) -> Optional[str]:
    for path in names:
        try:
            with open(path) as handle:
                return handle.read().strip()
        except OSError:
            continue
    return None


def report() -> Dict[str, object]:
    status = _status()
    found = {
        "python": "%d.%d.%d" % sys.version_info[:3],
        "uid": os.getuid(),
        "gid": os.getgid(),
        "cap_eff": status.get("CapEff"),
        "no_new_privs": status.get("NoNewPrivs"),
        "seccomp": status.get("Seccomp"),
        "process_vm_readv": _process_vm_readv(),
        "root_write": _write("/"),
        "project_write": _write(os.getcwd()),
        "tmp_write": _write("/tmp"),  # noqa: S108 - the guest's scratch is what is checked
        "interfaces": _interfaces(),
        "resolver": _resolves(),
    }  # type: Dict[str, object]
    for key, paths in CGROUP_FILES.items():
        found[key] = _cgroup(list(paths))
    return found


def main(argv: List[str]) -> int:
    with open(argv[1], "w") as handle:
        json.dump(report(), handle, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
