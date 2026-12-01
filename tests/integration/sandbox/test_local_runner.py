import hashlib
import os
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from orderwitness.models import Outcome
from orderwitness.sandbox import LocalRunner
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(str(path.relative_to(root)).encode())
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def test_victim_alone_passes(runner: LocalRunner, env_polluter: Path) -> None:
    receipt = runner.run(env_polluter, [VICTIM])
    assert receipt.completed
    assert receipt.exit_code == 0
    assert receipt.actual_order == (VICTIM,)
    assert [p.outcome for p in receipt.phases(VICTIM)] == [Outcome.PASSED] * 3


def test_polluter_then_victim_reproduces_the_failure(
    runner: LocalRunner, env_polluter: Path
) -> None:
    receipt = runner.run(env_polluter, [POLLUTER, UNRELATED, VICTIM])
    assert receipt.completed
    assert receipt.exit_code == 1
    assert receipt.actual_order == (POLLUTER, UNRELATED, VICTIM)
    (failed,) = [p for p in receipt.phases(VICTIM) if p.outcome is Outcome.FAILED]
    assert failed.signature is not None
    assert failed.signature.location == VICTIM_LOCATION


def test_each_run_is_a_fresh_process(runner: LocalRunner, env_polluter: Path) -> None:
    runner.run(env_polluter, [POLLUTER])
    assert runner.run(env_polluter, [VICTIM]).exit_code == 0


def test_requested_order_is_what_runs(runner: LocalRunner, env_polluter: Path) -> None:
    receipt = runner.run(env_polluter, [VICTIM, POLLUTER])
    assert receipt.actual_order == (VICTIM, POLLUTER)
    assert receipt.exit_code == 0


def test_missing_node_is_reported_as_drift(runner: LocalRunner, env_polluter: Path) -> None:
    receipt = runner.run(env_polluter, [VICTIM, "test_settings.py::test_removed"])
    assert receipt.exit_code == 4
    assert receipt.actual_order == ()
    assert receipt.collection is not None
    assert receipt.collection.drifted
    assert receipt.collection.missing == ("test_settings.py::test_removed",)


def test_host_environment_does_not_leak_into_the_run(
    runner: LocalRunner, env_polluter: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OW_FEATURE_FLAG", "set-by-the-host")
    assert runner.run(env_polluter, [VICTIM]).exit_code == 0


def test_hash_seed_is_pinned_and_recorded(runner: LocalRunner, env_polluter: Path) -> None:
    receipt = runner.run(env_polluter, [VICTIM])
    start = receipt.events[0]
    assert getattr(start, "hash_seed", None) == "0"


def test_read_only_project_is_left_unchanged(runner: LocalRunner, env_polluter: Path) -> None:
    before = tree_digest(env_polluter)
    receipt = runner.run(env_polluter, [POLLUTER, VICTIM])
    assert receipt.completed
    assert tree_digest(env_polluter) == before


@pytest.mark.parametrize("bad", ["-k", "--collect-only", " padded", "x\ny"])
def test_rejects_option_like_or_malformed_node_ids(
    runner: LocalRunner, env_polluter: Path, bad: str
) -> None:
    with pytest.raises(ValidationError):
        runner.run(env_polluter, [bad])


def test_rejects_an_empty_order(runner: LocalRunner, env_polluter: Path) -> None:
    with pytest.raises(ValueError, match="at least one"):
        runner.run(env_polluter, [])


def test_relative_interpreter_path_is_anchored_to_the_caller(
    env_polluter: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    venv_python = Path(sys.executable)
    monkeypatch.chdir(venv_python.parent.parent)
    relative = Path(os.path.relpath(venv_python))
    assert not relative.is_absolute()
    receipt = LocalRunner(python=relative).run(env_polluter, [VICTIM])
    # pytest is importable, so the venv interpreter ran rather than its symlink target.
    assert receipt.completed
    assert receipt.exit_code == 0
