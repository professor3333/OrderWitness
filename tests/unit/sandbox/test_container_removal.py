"""Removal must not return while the engine still lists the container."""

import subprocess

import pytest

from orderwitness.sandbox import ContainerRunner, ContainerRunnerError
from orderwitness.sandbox import container as container_module


class FakeEngine:
    """Answers client calls; the container stays listed for a given number of inspects."""

    def __init__(self, lingering_inspects: int) -> None:
        self.lingering = lingering_inspects
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, *args: str) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if args[:2] == ("container", "inspect"):
            if self.lingering > 0:
                self.lingering -= 1
                return subprocess.CompletedProcess(args, 0, "sha256:abc\n", "")
            return subprocess.CompletedProcess(args, 1, "", "No such container")
        return subprocess.CompletedProcess(args, 0, "", "")


def use(monkeypatch: pytest.MonkeyPatch, engine: FakeEngine) -> ContainerRunner:
    # A plain function is a descriptor, so it binds like the real method does.
    monkeypatch.setattr(ContainerRunner, "_client", lambda _runner, *args: engine(*args))
    monkeypatch.setattr(container_module, "_REMOVAL_POLL_S", 0.0)
    return ContainerRunner(image="guest")


def test_waits_while_removal_is_still_in_progress(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = FakeEngine(lingering_inspects=3)
    use(monkeypatch, engine)._remove("ow-run-x")
    inspects = [c for c in engine.calls if c[:2] == ("container", "inspect")]
    removals = [c for c in engine.calls if c[0] == "rm"]
    assert len(inspects) == 4
    assert len(removals) == 4


def test_returns_after_one_check_when_already_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = FakeEngine(lingering_inspects=0)
    use(monkeypatch, engine)._remove("ow-run-x")
    assert engine.calls == [
        ("rm", "--force", "ow-run-x"),
        ("container", "inspect", "--format", "{{.Id}}", "ow-run-x"),
    ]


def test_a_container_that_never_goes_away_is_an_infrastructure_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = use(monkeypatch, FakeEngine(lingering_inspects=10**9))
    monkeypatch.setattr(container_module, "_REMOVAL_TIMEOUT_S", 0.0)
    with pytest.raises(ContainerRunnerError, match="was not removed"):
        runner._remove("ow-run-x")
