"""The docker create command line is the isolation boundary, so every flag is pinned here."""

from pathlib import Path

import pytest

from orderwitness.sandbox import ContainerLimits, ContainerRunner, ContainerRunnerError, seccomp

PROJECT, INPUTS, OUTPUTS = Path("/src/project"), Path("/scratch/in"), Path("/scratch/out")
REQUESTED = ("tests/test_a.py::test_p", "tests/test_b.py::test_v")


def command(runner: ContainerRunner | None = None) -> list[str]:
    runner = runner or ContainerRunner(image="guest@sha256:" + "a" * 64)
    return runner.command("ow-run-test", PROJECT, INPUTS, OUTPUTS, REQUESTED)


def engine_flags(argv: list[str]) -> list[str]:
    return argv[: argv.index("guest@sha256:" + "a" * 64)]


@pytest.mark.parametrize(
    "flag",
    [
        "--pull=never",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--security-opt=seccomp={seccomp.PROFILE}",
        "--user=10001:10001",
        "--init",
        "--pids-limit=128",
        "--memory=1536m",
        "--memory-swap=1536m",
        "--cpus=2.0",
        "--tmpfs=/tmp:rw,nosuid,nodev,size=512m",
        "--ulimit=fsize=536870912",
        "--name=ow-run-test",
        "--label=org.orderwitness.run=1",
    ],
)
def test_isolation_flags_are_present(flag: str) -> None:
    assert flag in engine_flags(command())


def test_the_container_is_created_and_removed_by_the_runner_not_by_the_engine() -> None:
    argv = command()
    assert argv[1] == "create"
    assert "--rm" not in engine_flags(argv)


def test_only_the_project_and_inputs_are_mounted_and_both_read_only() -> None:
    mounts = [arg for arg in engine_flags(command()) if arg.startswith("--mount=")]
    assert mounts == [
        "--mount=type=bind,src=/src/project,dst=/workspace/project,readonly",
        "--mount=type=bind,src=/scratch/in,dst=/ow/in,readonly",
        "--mount=type=bind,src=/scratch/out,dst=/ow/out",
    ]


def test_no_privilege_or_host_namespace_flags() -> None:
    joined = " ".join(engine_flags(command()))
    for forbidden in ("--privileged", "--cap-add", "--pid=host", "--ipc=host", "docker.sock"):
        assert forbidden not in joined


def test_environment_is_exactly_the_declared_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OW_HOST_CANARY", "must-not-cross")
    runner = ContainerRunner(image="guest@sha256:" + "a" * 64, hash_seed="7")
    env_flags = [arg for arg in engine_flags(command(runner)) if arg.startswith("--env=")]
    assert env_flags == [
        "--env=HOME=/tmp",
        "--env=LC_ALL=C",
        "--env=PYTHONDONTWRITEBYTECODE=1",
        "--env=PYTHONHASHSEED=7",
        "--env=PYTHONNOUSERSITE=1",
        "--env=PYTHONPATH=/ow/in/plugin",
    ]
    assert "OW_HOST_CANARY" not in " ".join(command(runner))


def test_guest_command_uses_container_paths() -> None:
    argv = command()
    guest = argv[argv.index("guest@sha256:" + "a" * 64) + 1 :]
    assert guest[:3] == ["python", "-m", "pytest"]
    assert "--rootdir=/workspace/project" in guest
    assert "--ow-events=/ow/out/events.jsonl" in guest
    assert "--ow-order=/ow/in/order.txt" in guest
    assert guest[-2:] == ["tests/test_a.py", "tests/test_b.py"]


def test_limits_are_configurable() -> None:
    runner = ContainerRunner(
        image="guest@sha256:" + "a" * 64,
        limits=ContainerLimits(cpus=1.0, memory_mib=512, pids=64, scratch_mib=128),
    )
    flags = engine_flags(command(runner))
    assert {"--cpus=1.0", "--memory=512m", "--memory-swap=512m", "--pids-limit=64"} <= set(flags)
    assert {"--tmpfs=/tmp:rw,nosuid,nodev,size=128m", "--ulimit=fsize=134217728"} <= set(flags)


@pytest.mark.parametrize("bad", ["/src/a,b", "/src/line\nbreak"])
def test_paths_that_would_break_mount_syntax_are_rejected(bad: str) -> None:
    runner = ContainerRunner(image="guest@sha256:" + "a" * 64)
    with pytest.raises(ContainerRunnerError, match="cannot be mounted safely"):
        runner.command("ow-run-test", Path(bad), INPUTS, OUTPUTS, REQUESTED)


def test_collect_mode_lists_without_an_order_file_or_running() -> None:
    runner = ContainerRunner(image="guest@sha256:" + "a" * 64)
    argv = runner.command("ow-run-test", PROJECT, INPUTS, OUTPUTS, None, paths=("tests",))
    guest = argv[argv.index("guest@sha256:" + "a" * 64) + 1 :]
    assert "--collect-only" in guest
    assert not any(arg.startswith("--ow-order") for arg in guest)
    assert guest[-1] == "tests"


def test_declared_project_environment_is_passed_after_the_base_environment() -> None:
    runner = ContainerRunner(
        image="guest@sha256:" + "a" * 64,
        project_environment={"TEST_FILES_LOCATION": "test/test_files"},
    )
    env_flags = [arg for arg in engine_flags(command(runner)) if arg.startswith("--env=")]
    assert "--env=TEST_FILES_LOCATION=test/test_files" in env_flags
    assert len(env_flags) == 7


def test_unsafe_project_environment_is_rejected() -> None:
    with pytest.raises(ValueError, match="reserved"):
        ContainerRunner(image="guest", project_environment={"PYTEST_ADDOPTS": "-p evil"})


def test_intervention_spec_is_passed_only_when_requested() -> None:
    runner = ContainerRunner(image="guest@sha256:" + "a" * 64)
    with_spec = runner.command(
        "ow-run-test", PROJECT, INPUTS, OUTPUTS, REQUESTED, intervention=True
    )
    assert "--ow-intervention=/ow/in/intervention.json" in with_spec
    assert not any(arg.startswith("--ow-intervention") for arg in command())


def test_observe_spec_is_passed_only_when_requested() -> None:
    runner = ContainerRunner(image="guest@sha256:" + "a" * 64)
    with_spec = runner.command("ow-run-test", PROJECT, INPUTS, OUTPUTS, REQUESTED, observe=True)
    assert "--ow-observe=/ow/in/observe.json" in with_spec
    assert not any(arg.startswith("--ow-observe") for arg in command())


def test_an_engine_that_stops_answering_is_an_infrastructure_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    hung = tmp_path / "docker"
    hung.write_text("#!/bin/sh\nsleep 30\n")
    hung.chmod(0o755)
    monkeypatch.setattr("orderwitness.sandbox.container._CLIENT_TIMEOUT_S", 0.2)
    runner = ContainerRunner(image="orderwitness-guest:never", docker=str(hung))
    with pytest.raises(ContainerRunnerError, match="did not answer 'image' within"):
        runner.image_id()
    with pytest.raises(ContainerRunnerError, match="did not answer 'kill'"):
        runner._kill("ow-run-hung")


def test_a_scratch_copy_runs_pytest_in_a_writable_copy_behind_the_read_only_mount() -> None:
    argv = command(ContainerRunner(image="guest@sha256:" + "a" * 64, scratch_copy=True))
    image_at = argv.index("guest@sha256:" + "a" * 64)
    assert f"--mount=type=bind,src={PROJECT},dst=/workspace/project,readonly" in argv[:image_at]
    assert argv[image_at + 1 : image_at + 3] == ["/bin/sh", "-c"]
    prologue = argv[image_at + 3]
    assert prologue.startswith("cp -R /workspace/project /tmp/project && chmod -R u+w /tmp/project")
    assert prologue.endswith('cd /tmp/project && unset PWD OLDPWD && exec "$@"')
    assert argv[image_at + 4] == "ow-scratch"
    assert argv[image_at + 5 : image_at + 8] == ["python", "-m", "pytest"]
    assert "--rootdir=/tmp/project" in argv
    assert "--rootdir=/workspace/project" not in argv


def test_the_default_runs_in_the_read_only_mount() -> None:
    argv = command()
    assert "/bin/sh" not in argv
    assert "--rootdir=/workspace/project" in argv


@pytest.mark.parametrize(
    ("scratch_copy", "root"),
    [(False, "/workspace/project"), (True, "/tmp/project")],  # noqa: S108 - a container path
)
def test_source_roots_follow_the_recorder_on_the_import_path(scratch_copy: bool, root: str) -> None:
    runner = ContainerRunner(
        image="guest@sha256:" + "a" * 64, scratch_copy=scratch_copy, source_roots=("src", "lib")
    )
    path = f"--env=PYTHONPATH=/ow/in/plugin:{root}/src:{root}/lib"
    assert path in engine_flags(command(runner))


def test_a_source_root_outside_the_project_is_refused() -> None:
    with pytest.raises(ValueError, match="plain path inside the project"):
        ContainerRunner(image="guest", source_roots=("../elsewhere",))
