"""The disposable VM's life, with stand-ins for Lima and the engine inside it (ADR 0056)."""

from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from orderwitness.sandbox import vm
from orderwitness.sandbox.vm import Machines, VmError, checked_shares
from tests.unit.sandbox.vm_host import ROOTFUL, SEALED, Host, built, machines, python


def clones(home: Path) -> list[str]:
    """Every trace of a clone: its VM, its scratch directory or its lock."""
    found = [*home.glob("lima/ow-run-*"), *home.glob("scratch/*"), *home.glob("locks/ow-run-*")]
    return [path.name for path in found]


def test_the_base_is_built_once_checked_and_stopped(tmp_path: Path) -> None:
    host = Host()
    base = machines(tmp_path, host).build()
    assert host.calls == ["version", "start", "docker info", "stop"]
    assert (base.lima, base.engine, base.kernel) == ("2.3.2", "29.10.2", "6.12.0")
    assert base.template_sha256.startswith(base.name.removeprefix("ow-base-"))

    again = Host()
    assert machines(tmp_path, again).build() == base
    assert again.calls == []


@pytest.mark.parametrize(
    "host",
    [Host(fails="start"), Host(fails="stop"), Host(engine=ROOTFUL), Host(engine="nonsense")],
    ids=["does not start", "does not stop", "rootful engine", "unreadable engine"],
)
def test_a_build_that_does_not_finish_leaves_no_base(tmp_path: Path, host: Host) -> None:
    unfinished = machines(tmp_path, host)
    with pytest.raises(VmError):
        unfinished.build()
    assert unfinished.base() is None
    assert list((tmp_path / "vm" / "lima").iterdir()) == []


def test_a_changed_template_needs_a_new_base_which_replaces_the_old_one(tmp_path: Path) -> None:
    home = built(tmp_path)
    changed = tmp_path / "changed.yaml"
    changed.write_bytes(vm.TEMPLATE.read_bytes() + b"# one more line\n")
    other = Machines(home=tmp_path / "vm", run=Host(), template=changed)
    assert other.base() is None
    failing = Machines(home=home, run=Host(fails="start"), template=changed)
    with pytest.raises(VmError):
        failing.build()
    assert machines(tmp_path, Host()).base() is not None, "a failed build deletes no other base"

    name = other.build().name
    assert name != machines(tmp_path, Host()).base_name()
    assert [path.name for path in (home / "lima").iterdir()] == [name]
    assert [path.name for path in (home / "bases").iterdir()] == [f"{name}.json"]


def test_two_builds_do_not_run_at_once(tmp_path: Path) -> None:
    home = built(tmp_path)
    with (home / "locks" / "build.lock").open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        with pytest.raises(VmError, match="another ow vm-build is running"):
            machines(tmp_path, Host()).build()


def test_a_run_without_a_base_says_how_to_build_one(tmp_path: Path) -> None:
    host = Host()
    with pytest.raises(VmError, match="ow vm-build"):
        machines(tmp_path, host).execute(python(""))
    assert host.calls == []


def test_the_clone_is_sealed_before_it_holds_an_image_or_serves_the_command(
    tmp_path: Path,
) -> None:
    home = built(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    seen = tmp_path / "seen.json"
    host = Host()
    ran = machines(tmp_path, host).execute(
        python(f"import json, os; json.dump(dict(os.environ), open({str(seen)!r}, 'w'))"),
        shares=[project],
        images=[tmp_path / "images.tar"],
        limit_s=600,
        environment={
            **os.environ,
            "DOCKER_HOST": "tcp://elsewhere",
            "DOCKER_CONTEXT": "elsewhere",
            "DOCKER_TLS_VERIFY": "1",
        },
    )
    assert host.calls == ["clone", "start", "seal", "check", "docker info", "docker load", "delete"]

    clone = host.argvs[0]
    assert [word for word in clone if "mount" in word] == [
        f"--mount-only={project.resolve()}",
        next(word for word in clone if word.endswith(":w")),
    ]
    scratch = next(word for word in clone if word.endswith(":w"))[len("--mount-only=") : -2]
    assert set(vm.HOST_SIDE) <= set(clone)
    assert host.argvs[2][-1] == "720", "the VM outlives the limit by the grace period only"

    name = next(word for word in clone if word.startswith("ow-run-"))
    environment = json.loads(seen.read_text())
    assert environment["DOCKER_HOST"] == f"unix://{home}/lima/{name}/sock/docker.sock"
    assert environment["TMPDIR"] == scratch
    assert "DOCKER_CONTEXT" not in environment
    assert "DOCKER_TLS_VERIFY" not in environment

    assert ran.seal == vm.SEALED
    assert (ran.exit_status, ran.stopped_at_limit) == (0, False)
    assert (ran.shared_directories, ran.image_archives, ran.limit_s) == (1, 1, 600)
    assert str(tmp_path) not in ran.model_dump_json(), "the record names no path"
    assert clones(home) == []


@pytest.mark.parametrize(
    ("host", "why"),
    [
        (Host(seal=SEALED.replace("sudo refused", "sudo allowed")), "sudo is allowed, not refused"),
        (Host(seal=SEALED.replace("egress refused", "egress open")), "egress is open, not refused"),
        (Host(seal=SEALED.replace("active", "missing")), "deadline is missing, not active"),
        (Host(shares="shares writable"), "shares is writable, not read-only"),
        (Host(shares="shares unproven"), "shares is unproven, not read-only"),
        (Host(shares="", seal=""), "shares is not reported, not read-only; sudo is not reported"),
    ],
)
def test_a_clone_that_is_not_sealed_never_runs_anything(
    tmp_path: Path, host: Host, why: str
) -> None:
    home = built(tmp_path)
    ran = tmp_path / "ran"
    with pytest.raises(VmError, match=re.escape(why)):
        machines(tmp_path, host).execute(
            python(f"open({str(ran)!r}, 'w')"), images=[tmp_path / "images.tar"]
        )
    assert host.calls == ["clone", "start", "seal", "check", "delete"]
    assert not ran.exists()
    assert clones(home) == []


@pytest.mark.parametrize("fails", ["clone", "start", "seal", "check", "docker info", "docker load"])
def test_whatever_fails_the_clone_is_deleted_and_the_command_never_runs(
    tmp_path: Path, fails: str
) -> None:
    home = built(tmp_path)
    ran = tmp_path / "ran"
    with pytest.raises(VmError, match="went wrong"):
        machines(tmp_path, Host(fails=fails)).execute(
            python(f"open({str(ran)!r}, 'w')"), images=[tmp_path / "images.tar"]
        )
    assert not ran.exists()
    assert clones(home) == []


def test_a_vm_that_does_not_start_says_why_before_its_log_is_deleted(tmp_path: Path) -> None:
    home = built(tmp_path)
    log = '{"level":"fatal","msg":"virtiofsd exited","time":"now"}\nnot an object\n["a list"]\n'
    log += "x" * 400 + "\n"
    with pytest.raises(VmError) as raised:
        machines(tmp_path, Host(fails="start", log=log)).execute(python(""))
    assert str(raised.value).splitlines() == [
        "limactl start failed: start went wrong",
        "  Lima's log ends with:",
        "  fatal: virtiofsd exited",
        "  not an object",
        '  ["a list"]',
        f"  {'x' * 300}…",
    ]
    assert clones(home) == []


def test_an_engine_that_is_not_rootless_is_refused(tmp_path: Path) -> None:
    home = built(tmp_path)
    with pytest.raises(VmError, match="does not run rootless"):
        machines(tmp_path, Host(engine=ROOTFUL)).execute(python(""))
    assert clones(home) == []


def test_a_command_that_cannot_start_is_an_error_and_its_own_failure_is_not(
    tmp_path: Path,
) -> None:
    home = built(tmp_path)
    with pytest.raises(VmError, match="no-such-program could not be run"):
        machines(tmp_path, Host()).execute(["no-such-program"])
    ran = machines(tmp_path, Host()).execute(python("raise SystemExit(7)"))
    assert (ran.exit_status, ran.stopped_at_limit) == (7, False)
    assert clones(home) == []


def test_at_the_limit_the_command_is_stopped_and_the_clone_deleted(tmp_path: Path) -> None:
    home = built(tmp_path)
    ran = machines(tmp_path, Host()).execute(python("import time; time.sleep(60)"), limit_s=1)
    assert (ran.exit_status, ran.stopped_at_limit) == (None, True)
    assert clones(home) == []


def test_a_command_that_ignores_the_interrupt_is_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(vm, "STOP_GRACE_S", 0.2)
    code = "import signal, time; signal.signal(signal.SIGINT, signal.SIG_IGN); time.sleep(60)"
    assert vm.supervise(python(code), os.environ, 0.5) == (None, True)


@pytest.fixture(params=[signal.default_int_handler, signal.SIG_IGN], ids=["shell", "background"])
def sigint(request: pytest.FixtureRequest) -> Iterator[None]:
    """SIGINT as a program finds it when started from a prompt, and with ``&`` in a script."""
    before = signal.signal(signal.SIGINT, request.param)
    yield
    assert signal.getsignal(signal.SIGINT) is request.param, "this process's own choice stands"
    signal.signal(signal.SIGINT, before)


@pytest.mark.usefixtures("sigint")
@pytest.mark.parametrize("ending", [signal.SIGTERM, signal.SIGHUP])
def test_a_terminated_run_interrupts_its_command_and_deletes_its_clone(
    tmp_path: Path, ending: signal.Signals
) -> None:
    home = built(tmp_path)
    ready, closed = tmp_path / "ready", tmp_path / "closed"
    code = (
        "import pathlib, time\n"
        "try:\n"
        f"    pathlib.Path({str(ready)!r}).touch()\n"
        "    time.sleep(60)\n"
        "except KeyboardInterrupt:\n"
        f"    pathlib.Path({str(closed)!r}).touch()\n"
    )

    def end_once_ready() -> None:
        for _ in range(600):
            if ready.exists():
                break
            time.sleep(0.05)
        os.kill(os.getpid(), ending)

    before = signal.getsignal(ending)
    ender = threading.Thread(target=end_once_ready)
    ender.start()
    with pytest.raises(KeyboardInterrupt):
        machines(tmp_path, Host()).execute(python(code))
    ender.join()
    assert closed.exists(), "the command had the chance to clean up"
    assert signal.getsignal(ending) == before
    assert clones(home) == []


def test_the_next_run_deletes_what_a_killed_run_left_and_nothing_a_live_one_owns(
    tmp_path: Path,
) -> None:
    home = built(tmp_path)
    for name in ("ow-run-killed", "ow-run-live"):
        (home / "lima" / name).mkdir()
        (home / "scratch" / name / "ow-run-x" / "out").mkdir(parents=True)
        (home / "scratch" / name / "ow-run-x" / "out").chmod(0o555)
        (home / "locks" / f"{name}.lock").touch()
    (home / "scratch" / "ow-run-before-its-vm").mkdir()
    said: list[str] = []
    with (home / "locks" / "ow-run-live.lock").open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        machines(tmp_path, Host()).execute(python(""), say=said.append)
    assert set(clones(home)) == {"ow-run-live", "ow-run-live.lock"}
    assert said[:2] == [
        "removed ow-run-before-its-vm, left by a run that was killed",
        "removed ow-run-killed, left by a run that was killed",
    ]
    assert machines(tmp_path, Host()).base() is not None, "the base is never swept"


def test_only_a_project_directory_can_be_shared(tmp_path: Path) -> None:
    project, other = tmp_path / "project", tmp_path / "other"
    (project / "src").mkdir(parents=True)
    other.mkdir()
    (tmp_path / "file").touch()
    (tmp_path / "a,b").mkdir()
    link = tmp_path / "link"
    link.symlink_to(project)

    assert checked_shares([project, other, link]) == (project.resolve(), other.resolve())
    for share, why in [
        (tmp_path / "missing", "not a directory"),
        (tmp_path / "file", "not a directory"),
        (tmp_path / "a,b", "cannot be shared"),
        (Path.home(), "holds the home directory"),
        (Path.home().parent, "holds the home directory"),
        (Path("/"), "holds the home directory"),
    ]:
        with pytest.raises(ValueError, match=why):
            checked_shares([share])
    with pytest.raises(ValueError, match="is inside"):
        checked_shares([project, project / "src"])


def scripts() -> list[str]:
    """The template's provisioning scripts, without their YAML indentation."""
    found: list[list[str]] = []
    inside = False
    for line in vm.TEMPLATE.read_text(encoding="utf-8").splitlines():
        if line == "  script: |":
            found.append([])
            inside = True
        elif inside and (line.startswith("    ") or not line):
            found[-1].append(line[4:])
        else:
            inside = False
    return ["\n".join(script) + "\n" for script in found]


def embedded(script: str, tag: str) -> str:
    match = re.search(rf"<<'{tag}'\n(.*?)\n{tag}\n", script, re.DOTALL)
    assert match is not None, tag
    return match.group(1) + "\n"


def test_the_template_pins_what_it_installs_and_shares_nothing() -> None:
    text = vm.TEMPLATE.read_text(encoding="utf-8")
    images = re.findall(r"^- location: (\S+)\n  arch: (\S+)\n  digest: (\S+)$", text, re.MULTILINE)
    assert [arch for _, arch, _ in images] == ['"aarch64"', '"x86_64"']
    assert all(re.fullmatch(r'"sha512:[0-9a-f]{128}"', digest) for _, _, digest in images)
    assert text.count("- location:") == len(images)
    assert len(re.findall(r"(?:engine|extras)=[0-9a-f]{64}\b", text)) == 4
    assert "sha256sum -c -" in text
    assert re.search(r"URIs: http://snapshot\.debian\.org/archive/debian/\d{8}T000000Z", text)
    for setting in (
        "\nmounts: []\n",
        '\nmountType: "virtiofs"\n',
        "\n  forwardAgent: false\n",
        "\n  loadDotSSHPubKeys: false\n",
        "\npropagateProxyEnv: false\n",
    ):
        assert setting in text


def test_every_script_in_the_template_parses() -> None:
    bash = shutil.which("bash")
    assert bash is not None
    system, user = scripts()
    for script in (system, user, embedded(system, "SEAL"), embedded(system, "CHECK")):
        checked = subprocess.run([bash, "-n"], input=script, text=True, capture_output=True)
        assert checked.returncode == 0, checked.stderr


def test_the_seal_drops_by_default_and_takes_sudo_away_last() -> None:
    system = scripts()[0]
    rules = embedded(system, "RULES")
    assert rules.count("policy drop;") == 3
    assert rules.count("policy accept;") == 0
    seal = embedded(system, "SEAL")
    steps = [seal.index(step) for step in ("nft -f", "systemd-run", "mkdir", "/etc/sudoers.d")]
    assert steps == sorted(steps)
    check = embedded(system, "CHECK")
    for name, value in vm.SEALED.items():
        assert f"{name} {value}" in check or f"{name}={value}" in seal
