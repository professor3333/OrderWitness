"""``ow vm-build`` and ``ow vm-run`` from the command line, with Lima stood in for (ADR 0056)."""

from __future__ import annotations

import json
from functools import partial
from pathlib import Path

import pytest

from orderwitness import cli
from orderwitness.sandbox.vm import Machines
from tests.unit.sandbox.vm_host import Host, python


def ow(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *argv: str, host: Host | None = None
) -> int:
    monkeypatch.setattr(cli, "Machines", partial(Machines, run=host or Host()))
    return cli.main([argv[0], "--home", str(tmp_path / "vm"), *argv[1:]])


def test_the_command_line_builds_runs_and_passes_the_status_through(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert ow(monkeypatch, tmp_path, "vm-run", "--", "true") == 3
    assert "build it with ow vm-build" in capsys.readouterr().err

    assert ow(monkeypatch, tmp_path, "vm-build") == 0
    shown = capsys.readouterr()
    assert "engine: 29.10.2, rootless, kernel 6.12.0" in shown.out
    assert "a few minutes" in shown.err

    report = tmp_path / "run.json"
    command = python("import sys; print(sys.argv[1:]); sys.exit(5)")
    status = ow(
        monkeypatch, tmp_path, "vm-run", "--json", str(report), "--", *command, "--limit", "--"
    )
    assert status == 5, "options after -- belong to the command"
    assert json.loads(report.read_text())["exit_status"] == 5
    assert "sealed; rootless engine" in capsys.readouterr().err

    killed = python("import os, signal; os.kill(os.getpid(), signal.SIGKILL)")
    assert ow(monkeypatch, tmp_path, "vm-run", "--", *killed) == 137

    slow = python("import time; time.sleep(60)")
    assert ow(monkeypatch, tmp_path, "vm-run", "--limit", "1", "--", *slow) == 3
    assert "stopped at the limit of 1 s" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("argv", "why"),
    [
        ([], "no command given"),
        (["--"], "no command given"),
        (["--limit", "0", "--", "true"], "--limit must be at least 1 second"),
        (["--share", "missing", "--", "true"], "--share: not a directory"),
        (["--images", "missing.tar", "--", "true"], "--images: not a file"),
    ],
)
def test_bad_input_is_rejected_before_any_vm_starts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    why: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    host = Host()
    assert ow(monkeypatch, tmp_path, "vm-run", *argv, host=host) == 2
    assert why in capsys.readouterr().err
    assert host.calls == []
