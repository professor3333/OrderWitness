"""Every replay of a job that loads its model per decision runs with the model unloaded."""

import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import pytest

from orderwitness import cli
from orderwitness.cli import main
from orderwitness.controller.quiet import QuietRunner
from orderwitness.models import StateHandle
from orderwitness.sandbox import Intervention
from orderwitness.sandbox.receipt import RunReceipt

RECEIPT = cast(RunReceipt, object())


class Recording:
    def __init__(self, events: list[Any]) -> None:
        self.events = events

    def run(
        self,
        project: Path,
        order: Sequence[str],
        intervention: Intervention | None = None,
        **options: str | None,
    ) -> RunReceipt:
        self.events.append(("run", project, tuple(order), intervention, options))
        return RECEIPT


def test_the_hook_runs_before_every_replay_and_the_replay_is_passed_on_unchanged() -> None:
    events: list[Any] = []
    runner = QuietRunner(Recording(events), lambda: events.append("release"))
    restore = Intervention("restore", StateHandle.parse("env:OW_UNRELATED_SETTING"), "t::v")
    project = Path("project")
    assert runner.run(project, ["t::p", "t::v"]) is RECEIPT
    assert runner.run(project, ["t::p", "t::v"], restore) is RECEIPT
    assert runner.run(project, ["t::p", "t::v"], observe="t::v") is RECEIPT
    assert events == [
        "release",
        ("run", project, ("t::p", "t::v"), None, {}),
        "release",
        ("run", project, ("t::p", "t::v"), restore, {}),
        "release",
        ("run", project, ("t::p", "t::v"), None, {"observe": "t::v"}),
    ]


def test_a_replay_that_fails_still_came_after_the_hook() -> None:
    events: list[str] = []

    class Failing:
        def run(
            self, project: Path, order: Sequence[str], *rest: Any, **options: Any
        ) -> RunReceipt:
            events.append("run")
            raise RuntimeError("the engine is down")

    runner = QuietRunner(Failing(), lambda: events.append("release"))
    with pytest.raises(RuntimeError, match="engine"):
        runner.run(Path("project"), ["t::v"])
    assert events == ["release", "run"]


INCIDENT = Path(__file__).parents[3] / "examples" / "env_polluter.incident.json"


@pytest.mark.parametrize(
    "extra",
    [[], ["--model", "qwen2.5-coder-1.5b-instruct", "--replay"]],
    ids=["no model", "a replayed job"],
)
def test_loading_per_decision_is_refused_where_no_model_is_asked(
    extra: list[str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["investigate", "--incident", str(INCIDENT), "--project", str(tmp_path)]
    argv += ["--ledger", str(tmp_path / "job.db"), "--model-loaded", "decision", *extra]
    assert main(argv) == 2
    assert "--model-loaded decision needs --model" in capsys.readouterr().err


def test_a_job_that_loads_its_model_per_decision_unloads_it_before_every_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    class Served:
        def __init__(self, pin: Any, weights: Path, **options: Any) -> None:
            seen["model"] = pin.model_id

        def __enter__(self) -> "Served":
            seen["served"] = self
            return self

        def __exit__(self, *raised: object) -> None:
            seen["closed"] = True

        def release(self) -> None:
            seen["released"] = True

    class StopError(Exception):
        pass

    def job(ledger: Any, stores: Any, runner: Any, *rest: Any, **options: Any) -> None:
        seen.update(runner=runner, provider=options["provider"])
        raise StopError

    monkeypatch.setattr(cli, "ServedPerDecision", Served)
    monkeypatch.setattr(cli, "investigate", job)
    project = tmp_path / "project"
    project.mkdir()
    argv = ["investigate", "--incident", str(INCIDENT), "--project", str(project)]
    argv += ["--ledger", str(tmp_path / "job.db"), "--model", "qwen2.5-coder-1.5b-instruct"]
    argv += ["--weights", str(tmp_path / "model.gguf"), "--model-loaded", "decision"]
    argv += ["--unsandboxed-local", "--python", sys.executable]
    with pytest.raises(StopError):
        main(argv)
    assert seen["provider"] is seen["served"]
    assert isinstance(seen["runner"], QuietRunner)
    seen["runner"].before()
    assert seen["released"]
    assert seen["closed"]
