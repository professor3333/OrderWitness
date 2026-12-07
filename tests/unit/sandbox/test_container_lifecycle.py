"""A container is created before the timed run, so a timeout can always find and remove it.

When the engine created the container as part of a timed ``docker run``, a
timeout that fired during a slow creation found nothing to kill or remove, and
the engine then finished creating a container nobody removed. Creating it first,
in a separate bounded call, closes that window.
"""

import subprocess
from pathlib import Path

import pytest

from orderwitness.sandbox import ContainerRunner, ContainerRunnerError
from orderwitness.sandbox import container as container_module
from orderwitness.sandbox.process import Execution

ORDER = ["tests/test_a.py::test_x"]
NEVER_STARTED = "0001-01-01T00:00:00Z"


class Engine:
    """A fake engine that tracks each container's state through client calls."""

    def __init__(
        self, *, create_fails: bool = False, start_fails: bool = False, hangs: bool = False
    ) -> None:
        self.create_fails, self.start_fails, self.hangs = create_fails, start_fails, hangs
        self.states: dict[str, str] = {}
        self.calls: list[str] = []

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
        if self.start_fails:
            message = "Error response from daemon: failed to create task"
            return Execution(1, False, 5, message, False)
        self.states[name] = "running"
        if self.hangs:
            on_timeout = kwargs["on_timeout"]
            assert callable(on_timeout)
            on_timeout()
            return Execution(None, True, 15_000, "", False)
        self.states[name] = "exited"
        return Execution(1, False, 5, "", False)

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
