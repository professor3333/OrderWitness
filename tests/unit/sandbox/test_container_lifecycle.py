"""A container is created before the timed run, so a timeout can always find and remove it.

When the engine created the container as part of a timed ``docker run``, a
timeout that fired during a slow creation found nothing to kill or remove, and
the engine then finished creating a container nobody removed. Creating it first,
in a separate bounded call, closes that window.
"""

import stat
import subprocess
from pathlib import Path

import pytest

from orderwitness.models.handle import StateHandle
from orderwitness.sandbox import ContainerRunner, ContainerRunnerError
from orderwitness.sandbox import container as container_module
from orderwitness.sandbox.process import Execution

ORDER = ["tests/test_a.py::test_x"]
NEVER_STARTED = "0001-01-01T00:00:00Z"


class Engine:
    """A fake engine that tracks each container's state through client calls."""

    def __init__(
        self,
        *,
        create_fails: bool = False,
        start_fails: bool = False,
        hangs: bool = False,
        exit_code: int = 1,
        says: str = "",
        writes: dict[str, bytes] | None = None,
    ) -> None:
        self.create_fails, self.start_fails, self.hangs = create_fails, start_fails, hangs
        self.exit_code, self.says = exit_code, says
        self.writes = writes or {}
        """What the guest writes to the files the runner made in its output directory."""
        self.states: dict[str, str] = {}
        self.calls: list[str] = []
        self.created: tuple[str, ...] = ()
        self.inputs: dict[str, bytes] = {}
        """The files in the read-only inputs while the container ran."""
        self.outputs: tuple[int, dict[str, tuple[int, int]]] | None = None
        """The output directory's mode, and each file's mode and size, while the container ran."""

    def client(self, *args: str) -> subprocess.CompletedProcess[str]:
        name = args[-1]
        if args[:2] == ("image", "inspect"):
            return self._done(args, 0, "sha256:" + "f" * 64)
        if args[0] == "create":
            self.calls.append("create")
            if self.create_fails:
                return self._done(args, 1, err="Error response from daemon: invalid mount config")
            created = next(a.removeprefix("--name=") for a in args if a.startswith("--name="))
            self.states[created] = "created"
            self.created = args
            return self._done(args, 0, "c" * 64)
        if args[0] == "kill":
            self.calls.append("kill")
            if self.states.get(name) != "running":
                return self._done(args, 1, err="is not running")
            self.states[name] = "exited"
            return self._done(args, 0)
        if args[0] == "rm":
            self.calls.append("rm")
            self.states.pop(name, None)
            return self._done(args, 0)
        if args[:2] == ("container", "inspect"):
            if name not in self.states:
                return self._done(args, 1, err="No such container")
            if "{{.State.StartedAt}}" in args:
                started = self.states[name] != "created"
                return self._done(args, 0, "2026-12-07T00:00:00Z" if started else NEVER_STARTED)
            return self._done(args, 0, "c" * 64)
        raise AssertionError(f"unexpected client call {args}")

    def execute(self, argv: list[str], **kwargs: object) -> Execution:
        assert argv[1:3] == ["start", "--attach"]
        name = argv[-1]
        self.calls.append("start")
        assert name in self.states, "the timed run started before the container existed"
        mount = next(a for a in self.created if a.endswith(",dst=/ow/in,readonly"))
        inputs = Path(mount.split(",")[1].removeprefix("src="))
        self.inputs = {path.name: path.read_bytes() for path in inputs.iterdir() if path.is_file()}
        mount = next(a for a in self.created if a.endswith(",dst=/ow/out"))
        outputs = Path(mount.split(",")[1].removeprefix("src="))
        self.outputs = (
            stat.S_IMODE(outputs.stat().st_mode),
            {p.name: (stat.S_IMODE(p.stat().st_mode), p.stat().st_size) for p in outputs.iterdir()},
        )
        if self.start_fails:
            message = "Error response from daemon: failed to create task"
            return Execution(1, False, 5, message, False)
        self.states[name] = "running"
        if self.hangs:
            on_timeout = kwargs["on_timeout"]
            assert callable(on_timeout)
            on_timeout()
            return Execution(None, True, 15_000, "", False)
        for filename, content in self.writes.items():
            (outputs / filename).write_bytes(content)
        self.states[name] = "exited"
        return Execution(self.exit_code, False, 5, self.says, False)

    @staticmethod
    def _done(
        args: tuple[str, ...], code: int, out: str = "", err: str = ""
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, code, out + "\n" if out else "", err)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    path = tmp_path / "project"
    path.mkdir()
    return path


def use(monkeypatch: pytest.MonkeyPatch, engine: Engine) -> ContainerRunner:
    monkeypatch.setattr(ContainerRunner, "_client", lambda _runner, *args: engine.client(*args))
    monkeypatch.setattr(container_module, "execute", engine.execute)
    monkeypatch.setattr(container_module, "_REMOVAL_POLL_S", 0.0)
    return ContainerRunner(image="guest")


def test_a_timeout_kills_and_removes_the_container_it_already_created(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine(hangs=True)
    receipt = use(monkeypatch, engine).run(project, ORDER)
    assert receipt.timed_out
    assert engine.calls == ["create", "start", "kill", "rm"]
    assert engine.states == {}


def test_a_finished_run_is_removed_without_a_kill(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine()
    receipt = use(monkeypatch, engine).run(project, ORDER)
    assert not receipt.timed_out
    assert engine.calls == ["create", "start", "rm"]
    assert engine.states == {}


def test_a_container_that_cannot_be_created_is_infrastructure(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine(create_fails=True)
    with pytest.raises(ContainerRunnerError, match="could not be created"):
        use(monkeypatch, engine).run(project, ORDER)
    assert "start" not in engine.calls
    assert engine.states == {}


def test_a_container_that_never_starts_is_infrastructure_and_is_removed(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine(start_fails=True)
    with pytest.raises(ContainerRunnerError, match="could not start"):
        use(monkeypatch, engine).run(project, ORDER)
    assert engine.calls == ["create", "start", "rm"]
    assert engine.states == {}


FOREIGN = [
    "[FATAL tini (7)] exec /bin/sh failed: Exec format error\n",
    "exec /usr/local/bin/python: exec format error\n",
]


@pytest.mark.parametrize("says", FOREIGN)
def test_an_image_for_another_processor_is_infrastructure_and_not_an_outcome(
    monkeypatch: pytest.MonkeyPatch, project: Path, says: str
) -> None:
    """The container starts and its program does not, so the engine itself reports no failure."""
    engine = Engine(says=says)
    runner = use(monkeypatch, engine)
    with pytest.raises(ContainerRunnerError, match="built for another processor"):
        runner.run(project, ORDER)
    with pytest.raises(ContainerRunnerError, match="built for another processor"):
        runner.run_tool(project, {}, TOOL, timeout_s=5.0)
    assert engine.states == {}


def test_a_test_that_runs_a_foreign_program_is_still_an_outcome(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine(says="OSError: [Errno 8] Exec format error: './tool'\n")
    receipt = use(monkeypatch, engine).run(project, ORDER)
    assert receipt.exit_code == 1


TOOL = ["python", "-c", "import tool"]


def environment(created: tuple[str, ...]) -> dict[str, str]:
    flags = (arg.removeprefix("--env=") for arg in created if arg.startswith("--env="))
    return dict(flag.split("=", 1) for flag in flags)


def test_a_tool_runs_in_a_replay_boundary_with_its_files_and_the_runner_options(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine()
    runner = use(monkeypatch, engine)
    ran = runner.run_tool(project, {"tool.py": b"print(1)\n"}, TOOL, timeout_s=5.0)
    assert not ran.timed_out
    assert engine.calls == ["create", "start", "rm"]
    assert engine.states == {}
    assert engine.inputs == {"tool.py": b"print(1)\n"}
    for flag in ("--network=none", "--read-only", "--cap-drop=ALL", "--pull=never"):
        assert flag in engine.created
    assert list(engine.created[-4:]) == ["guest", *TOOL]
    env = environment(engine.created)
    assert (env["PYTHONPATH"], env["PYTHONUNBUFFERED"]) == ("/ow/in", "1")
    assert env["PYTEST_ADDOPTS"] == "-p no:cacheprovider --rootdir=/workspace/project"
    assert env["PYTHONHASHSEED"] == runner.hash_seed


def test_a_tool_in_a_scratch_copy_gets_its_root_and_the_disabled_plugins(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine()
    use(monkeypatch, engine)
    runner = ContainerRunner(image="guest", scratch_copy=True, disabled_plugins=("randomly",))
    runner.run_tool(project, {}, TOOL, timeout_s=5.0)
    env = environment(engine.created)
    assert env["PYTEST_ADDOPTS"] == "-p no:cacheprovider -p no:randomly --rootdir=/tmp/project"
    prologue = ["/bin/sh", "-c", container_module.SCRATCH_PROLOGUE, "ow-scratch"]
    assert list(engine.created[-8:]) == ["guest", *prologue, *TOOL]


def test_a_tool_that_runs_too_long_is_killed_and_removed(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine(hangs=True)
    assert use(monkeypatch, engine).run_tool(project, {}, TOOL, timeout_s=5.0).timed_out
    assert engine.calls == ["create", "start", "kill", "rm"]
    assert engine.states == {}


@pytest.mark.parametrize("name", ["../tool.py", "sub/tool.py", ".hidden"])
def test_a_tool_file_must_have_a_plain_name(
    monkeypatch: pytest.MonkeyPatch, project: Path, name: str
) -> None:
    engine = Engine()
    with pytest.raises(ContainerRunnerError, match="plain file name"):
        use(monkeypatch, engine).run_tool(project, {name: b""}, TOOL, timeout_s=5.0)
    assert engine.calls == []


def test_a_guest_may_write_only_to_the_event_file_the_runner_made(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine()
    use(monkeypatch, engine).run(project, ORDER)
    assert engine.outputs == (0o555, {"events.jsonl": (0o666, 0)})


def test_a_capture_may_also_write_the_state_file_the_runner_made(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine()
    use(monkeypatch, engine).capture(project, ORDER, StateHandle(kind="env", name="OW_X"), ORDER[0])
    assert engine.outputs == (0o555, {"events.jsonl": (0o666, 0), "state.json": (0o666, 0)})


def test_a_tool_may_write_nothing_to_the_output_directory(
    monkeypatch: pytest.MonkeyPatch, project: Path
) -> None:
    engine = Engine()
    use(monkeypatch, engine).run_tool(project, {}, ["python", "-V"], timeout_s=5)
    assert engine.outputs == (0o555, {})


def test_a_script_runs_alone_in_the_image_and_its_one_file_comes_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = Engine(exit_code=0, writes={"output.json": b'{"read": true}\n'})
    output = use(monkeypatch, engine).run_script(b"print(1)\n", timeout_s=5, max_bytes=100)
    assert output == b'{"read": true}\n'
    assert engine.inputs == {"script.py": b"print(1)\n"}
    assert engine.outputs == (0o555, {"output.json": (0o666, 0)})
    assert engine.created[-4:] == ("python", "-I", "/ow/in/script.py", "/ow/out/output.json")
    project = next(a for a in engine.created if ",dst=/workspace/project," in a)
    assert project.endswith(",readonly")
    assert engine.calls == ["create", "start", "rm"]


@pytest.mark.parametrize(
    ("engine", "message"),
    [
        (Engine(exit_code=2, writes={"output.json": b"{}"}), "the script exited with 2"),
        (Engine(hangs=True), "the script timed out"),
        (Engine(exit_code=0), "the script wrote 0 bytes, not 1 to 100"),
        (Engine(exit_code=0, writes={"output.json": b"x" * 101}), "wrote 101 bytes, not 1 to 100"),
    ],
)
def test_a_script_that_fails_runs_too_long_or_writes_nothing_or_too_much_is_an_error(
    monkeypatch: pytest.MonkeyPatch, engine: Engine, message: str
) -> None:
    with pytest.raises(ContainerRunnerError, match=message):
        use(monkeypatch, engine).run_script(b"", timeout_s=5, max_bytes=100)
    assert engine.calls[-1] == "rm"
