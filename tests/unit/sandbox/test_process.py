import os
import sys
import time
from pathlib import Path

import pytest

from orderwitness.sandbox.process import MAX_OUTPUT_BYTES, TailBuffer, execute

ENV = {"PATH": os.defpath}


def python(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_normal_exit_reports_code_and_output(tmp_path: Path) -> None:
    calls: list[str] = []
    result = execute(
        python("print('hello'); raise SystemExit(3)"),
        cwd=tmp_path,
        env=ENV,
        timeout_s=10,
        on_timeout=lambda: calls.append("timeout"),
    )
    assert result.exit_code == 3
    assert not result.timed_out
    assert result.output_tail.strip() == "hello"
    assert not result.output_truncated
    assert calls == []


def test_timeout_runs_the_hook_once_and_reports_no_exit_code(tmp_path: Path) -> None:
    calls: list[str] = []
    result = execute(
        python("import time; time.sleep(30)"),
        cwd=tmp_path,
        env=ENV,
        timeout_s=0.5,
        on_timeout=lambda: calls.append("timeout"),
    )
    assert result.timed_out
    assert result.exit_code is None
    assert calls == ["timeout"]
    assert result.wall_ms < 10_000


def test_a_failing_timeout_hook_still_kills_the_child(tmp_path: Path) -> None:
    pidfile = tmp_path / "child.pid"

    def broken_hook() -> None:
        raise RuntimeError("cleanup failed")

    code = f"import os, time; open({str(pidfile)!r}, 'w').write(str(os.getpid())); time.sleep(30)"
    with pytest.raises(RuntimeError, match="cleanup failed"):
        execute(python(code), cwd=tmp_path, env=ENV, timeout_s=1.0, on_timeout=broken_hook)
    pid = int(pidfile.read_text())
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and is_alive(pid):
        time.sleep(0.05)
    assert not is_alive(pid)


def is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_tail_buffer_keeps_the_last_bytes_and_flags_truncation() -> None:
    buffer = TailBuffer(4)
    buffer.feed(b"abc")
    assert (buffer.tail, buffer.truncated) == (b"abc", False)
    buffer.feed(b"defg")
    assert (buffer.tail, buffer.truncated) == (b"defg", True)


def test_output_limit_is_eight_kibibytes() -> None:
    assert MAX_OUTPUT_BYTES == 8 * 1024
