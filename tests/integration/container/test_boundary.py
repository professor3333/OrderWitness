"""Verify the container boundary from inside the guest.

A probe project, written here, holds one test per boundary. Each test attempts
what the boundary forbids or reads the kernel's view of a limit, and passes
only when the boundary holds. A negative control runs the same probes without
isolation to show they can fail.
"""

from __future__ import annotations

import os
import sys
import textwrap
from collections.abc import Iterator
from pathlib import Path

import pytest

from orderwitness.models import Outcome
from orderwitness.sandbox import ContainerRunner, LocalRunner, RunReceipt

PROBES = """
import ctypes
import errno
import os
import pathlib
import resource
import socket

import pytest


def _status(field):
    for line in pathlib.Path("/proc/self/status").read_text().splitlines():
        if line.startswith(field + ":"):
            return line.split(":", 1)[1].strip()
    raise AssertionError(field + " missing from /proc/self/status")


def _cgroup(name):
    return pathlib.Path("/sys/fs/cgroup", name).read_text().strip()


def test_network_is_unreachable():
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 53), timeout=3)


def test_dns_does_not_resolve():
    with pytest.raises(OSError):
        socket.getaddrinfo("example.com", 443)


def test_project_source_is_read_only():
    with pytest.raises(OSError):
        pathlib.Path("written_by_probe.txt").write_text("x")


def test_root_filesystem_is_read_only():
    with pytest.raises(OSError):
        pathlib.Path("/usr/local/written_by_probe").write_text("x")


def test_the_output_directory_takes_no_new_file():
    with pytest.raises(PermissionError):
        pathlib.Path("/ow/out/written_by_probe").write_text("x")


def test_no_file_can_grow_past_the_scratch_size():
    limit = 512 * 1024 * 1024
    assert resource.getrlimit(resource.RLIMIT_FSIZE) == (limit, limit)


def test_scratch_tmp_is_writable():
    path = pathlib.Path("/tmp/probe")
    path.write_text("ok")
    assert path.read_text() == "ok"


def test_runs_as_the_unprivileged_guest_user():
    assert (os.getuid(), os.geteuid()) == (10001, 10001)


def test_no_capabilities_remain():
    assert int(_status("CapEff"), 16) == 0
    assert int(_status("CapBnd"), 16) == 0


def test_privileges_cannot_be_regained():
    assert _status("NoNewPrivs") == "1"


def test_seccomp_filter_is_active():
    assert _status("Seccomp") == "2"


class _IoVec(ctypes.Structure):
    _fields_ = [("base", ctypes.c_void_p), ("len", ctypes.c_size_t)]


def test_process_memory_reads_are_refused():
    # The engine's default profile allows process_vm_readv on kernels from 4.8; ADR 0046 removes it.
    libc = ctypes.CDLL(None, use_errno=True)
    source = ctypes.create_string_buffer(b"probe", 8)
    target = ctypes.create_string_buffer(8)
    local = _IoVec(ctypes.cast(target, ctypes.c_void_p), 8)
    remote = _IoVec(ctypes.cast(source, ctypes.c_void_p), 8)
    read = libc.process_vm_readv
    read.restype = ctypes.c_ssize_t
    assert read(os.getpid(), ctypes.byref(local), 1, ctypes.byref(remote), 1, 0) == -1
    assert ctypes.get_errno() == errno.EPERM


def test_process_limit_is_enforced():
    assert _cgroup("pids.max") == "128"


def test_memory_limit_is_enforced_without_swap():
    assert _cgroup("memory.max") == str(1536 * 1024 * 1024)
    swap = pathlib.Path("/sys/fs/cgroup/memory.swap.max")
    if swap.exists():
        assert swap.read_text().strip() == "0"


def test_cpu_limit_is_enforced():
    quota, period = _cgroup("cpu.max").split()
    assert int(quota) / int(period) == 2.0


def test_host_environment_is_absent():
    assert "OW_HOST_CANARY" not in os.environ


def test_absolute_symlink_to_a_host_file_cannot_be_followed():
    with pytest.raises(OSError):
        pathlib.Path("absolute_escape").read_text()


def test_relative_symlink_out_of_the_project_cannot_be_followed():
    with pytest.raises(OSError):
        pathlib.Path("relative_escape").read_text()


def test_container_engine_socket_is_absent():
    assert not pathlib.Path("/var/run/docker.sock").exists()
"""

BOUNDARIES = [
    line.removeprefix("def ").split("(")[0]
    for line in PROBES.splitlines()
    if line.startswith("def test_")
]
NODES = [f"test_boundary.py::{name}" for name in BOUNDARIES]


def make_probe_project(root: Path) -> Path:
    """The probe project, beside a host canary file that its symlinks point at."""
    canary = root / "host_secret.txt"
    canary.write_text("host-only")
    project = root / "probe"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "test_boundary.py").write_text(textwrap.dedent(PROBES))
    (project / "absolute_escape").symlink_to(canary)
    (project / "relative_escape").symlink_to(Path("..") / canary.name)
    return project


def passed(receipt: RunReceipt, nodeid: str) -> bool:
    phases = receipt.phases(nodeid)
    return len(phases) == 3 and all(p.outcome is Outcome.PASSED for p in phases)


@pytest.fixture(scope="module")
def contained(guest_image: str, tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunReceipt]:
    project = make_probe_project(tmp_path_factory.mktemp("boundary"))
    previous = os.environ.get("OW_HOST_CANARY")
    os.environ["OW_HOST_CANARY"] = "set-on-the-host"
    try:
        yield ContainerRunner(image=guest_image, timeout_s=60).run(project, NODES)
    finally:
        if previous is None:
            del os.environ["OW_HOST_CANARY"]
        else:
            os.environ["OW_HOST_CANARY"] = previous


@pytest.mark.container
def test_the_probe_run_completed(contained: RunReceipt) -> None:
    assert contained.completed, contained.output_tail
    assert contained.actual_order == tuple(NODES)


@pytest.mark.container
@pytest.mark.parametrize("boundary", BOUNDARIES)
def test_boundary_holds_inside_the_container(contained: RunReceipt, boundary: str) -> None:
    assert passed(contained, f"test_boundary.py::{boundary}"), contained.output_tail


def test_negative_control_probes_fail_without_isolation(tmp_path: Path) -> None:
    """Run unsandboxed, the probes catch what is missing, so a pass above is meaningful."""
    project = make_probe_project(tmp_path)
    receipt = LocalRunner(python=Path(sys.executable)).run(project, NODES)
    assert receipt.completed, receipt.output_tail
    assert not passed(receipt, "test_boundary.py::test_project_source_is_read_only")
    assert not passed(receipt, "test_boundary.py::test_the_output_directory_takes_no_new_file")
    assert not passed(receipt, "test_boundary.py::test_no_file_can_grow_past_the_scratch_size")
    assert not passed(receipt, "test_boundary.py::test_process_memory_reads_are_refused")
    assert not passed(
        receipt, "test_boundary.py::test_absolute_symlink_to_a_host_file_cannot_be_followed"
    )
    if os.getuid() != 10001:
        assert not passed(receipt, "test_boundary.py::test_runs_as_the_unprivileged_guest_user")
