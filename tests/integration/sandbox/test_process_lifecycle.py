"""Runs must never leave processes behind: on timeout or after a normal exit."""

import os
import textwrap
import time
from pathlib import Path

from orderwitness.sandbox import LocalRunner
from tests.conftest import GuestInterpreter

SPAWN_CHILD = """
    import subprocess
    import sys
    import time
    from pathlib import Path

    def _spawn_sleeper():
        child = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(120)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        Path({pidfile!r}).write_text(str(child.pid))

    def test_hangs_with_a_child():
        _spawn_sleeper()
        time.sleep(120)

    def test_leaves_a_daemon_behind():
        _spawn_sleeper()
"""


def make_project(tmp_path: Path) -> tuple[Path, Path]:
    project = tmp_path / "project"
    project.mkdir()
    pidfile = tmp_path / "child.pid"
    (project / "pytest.ini").write_text("[pytest]\n")
    source = textwrap.dedent(SPAWN_CHILD).format(pidfile=str(pidfile))
    (project / "test_spawn.py").write_text(source)
    return project, pidfile


def is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def wait_until_dead(pid: int, within_s: float = 5.0) -> bool:
    deadline = time.monotonic() + within_s
    while time.monotonic() < deadline:
        if not is_alive(pid):
            return True
        time.sleep(0.05)
    return False


def test_timeout_kills_the_whole_process_group(tmp_path: Path, guest: GuestInterpreter) -> None:
    project, pidfile = make_project(tmp_path)
    runner = LocalRunner(python=guest.python, timeout_s=3.0)

    receipt = runner.run(project, ["test_spawn.py::test_hangs_with_a_child"])

    assert receipt.timed_out
    assert receipt.exit_code is None
    assert not receipt.completed
    assert receipt.wall_ms < 3000 + 5000
    assert receipt.actual_order == ("test_spawn.py::test_hangs_with_a_child",)
    assert wait_until_dead(int(pidfile.read_text()))


def test_background_processes_do_not_outlive_a_normal_run(
    tmp_path: Path, guest: GuestInterpreter
) -> None:
    project, pidfile = make_project(tmp_path)
    runner = LocalRunner(python=guest.python)

    receipt = runner.run(project, ["test_spawn.py::test_leaves_a_daemon_behind"])

    assert receipt.completed
    assert receipt.exit_code == 0
    assert wait_until_dead(int(pidfile.read_text()))
