"""Every runner built from an incident's configuration must honour its workspace."""

import argparse
from pathlib import Path

import pytest

from orderwitness.bundle.recipe import replay_recipe
from orderwitness.bundle.replay import replay_runner
from orderwitness.cli import _runner
from orderwitness.models.candidate import Candidate
from orderwitness.models.incident import Workspace
from orderwitness.verifier.service import container_runner
from tests.unit.verdicts import Keys, candidate, statement


def with_workspace(workspace: Workspace) -> Candidate:
    c = candidate()
    runner = c.incident.runner.model_copy(update={"workspace": workspace})
    return c.model_copy(update={"incident": c.incident.model_copy(update={"runner": runner})})


@pytest.mark.parametrize("workspace", list(Workspace))
def test_the_verifier_runs_in_the_candidates_workspace(workspace: Workspace) -> None:
    runner = container_runner(with_workspace(workspace))
    assert runner.scratch_copy is (workspace is Workspace.SCRATCH_COPY)


def test_replay_runs_in_the_recipes_workspace(keys: Keys) -> None:
    recipe = replay_recipe(statement(keys[1]))
    assert recipe is not None
    assert replay_runner(recipe, recipe.image).scratch_copy is False
    scratch = recipe.model_copy(
        update={"runner": recipe.runner.model_copy(update={"workspace": Workspace.SCRATCH_COPY})}
    )
    assert replay_runner(scratch, scratch.image).scratch_copy is True


@pytest.mark.parametrize("workspace", list(Workspace))
def test_the_cli_builds_runners_in_the_incidents_workspace(
    workspace: Workspace, tmp_path: Path
) -> None:
    args = argparse.Namespace(
        container="guest@sha256:" + "a" * 64, unsandboxed_local=False, project=tmp_path, python=None
    )
    runner = _runner(args, hash_seed="0", disabled_plugins=(), environment={}, workspace=workspace)
    assert runner.scratch_copy is (workspace is Workspace.SCRATCH_COPY)
