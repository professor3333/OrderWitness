import shutil
import stat
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

from orderwitness.bundle.manifest import Bundle, export_bundle
from orderwitness.bundle.replay import ReplayStatus, replay_bundle
from orderwitness.models import Verdict
from orderwitness.models.handle import StateHandle
from orderwitness.sandbox import LocalRunner
from orderwitness.sandbox.intervention import HandleState, Intervention
from orderwitness.sandbox.receipt import RunReceipt
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, load_private_key
from orderwitness.verifier.service import verify_candidate
from tests.integration.verifier.conftest import STAMP, StampedRunner
from tests.integration.verifier.test_service import make_candidate


@dataclass(frozen=True)
class IgnoresInterventions:
    """A broken runner that silently drops every intervention."""

    inner: StampedRunner

    def run(
        self, project: Path, order: Sequence[str], intervention: Intervention | None = None
    ) -> RunReceipt:
        return self.inner.run(project, order)

    def capture(
        self, project: Path, order: Sequence[str], handle: StateHandle, node: str
    ) -> tuple[RunReceipt, HandleState | None]:
        return self.inner.capture(project, order, handle, node)


@pytest.fixture
def project(env_polluter: Path, tmp_path: Path) -> Path:
    copy = tmp_path / "project"
    shutil.copytree(
        env_polluter, copy, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache")
    )
    for path in [copy, *copy.rglob("*")]:
        path.chmod(path.stat().st_mode | stat.S_IWUSR)
    return copy


def make_bundle(
    project: Path, runner: LocalRunner, key_dir: Path, tmp_path: Path, handle: str, **kw: object
) -> Bundle:
    candidate = make_candidate(project, handle)
    if kw.get("stale"):
        candidate = candidate.model_copy(update={"project_tree": "0" * 64})
    signed = verify_candidate(
        candidate,
        project,
        load_private_key(key_dir),
        runner_factory=lambda _c: StampedRunner(runner),
    )
    return export_bundle(
        signed.model_dump_json(),
        (key_dir / PUBLIC_KEY_FILE).read_bytes(),
        tmp_path / f"bundle-{handle.split(':')[1].lower()}",
    )


def test_replay_reproduces_a_supported_mechanism(
    runner: LocalRunner, project: Path, key_dir: Path, tmp_path: Path
) -> None:
    bundle = make_bundle(project, runner, key_dir, tmp_path, "env:OW_FEATURE_FLAG")
    result = replay_bundle(bundle, project, StampedRunner(runner))
    assert result.status is ReplayStatus.REPRODUCED
    assert result.replayed_verdict is Verdict.MECHANISM_SUPPORTED
    signed_report = bundle.signed.statement.report
    assert signed_report is not None
    assert result.seed == signed_report.seed
    assert result.same_image is True
    assert result.images == (STAMP,)
    assert all(arm.signed == arm.replayed for arm in result.arms)


def test_replay_reproduces_an_order_witness_only_verdict_with_a_new_seed(
    runner: LocalRunner, project: Path, key_dir: Path, tmp_path: Path
) -> None:
    bundle = make_bundle(project, runner, key_dir, tmp_path, "env:OW_UNRELATED_SETTING")
    result = replay_bundle(bundle, project, StampedRunner(runner), seed=4242)
    assert result.status is ReplayStatus.REPRODUCED
    assert result.replayed_verdict is Verdict.ORDER_WITNESS_ONLY
    assert result.seed == 4242


def test_a_runner_that_drops_interventions_does_not_reproduce(
    runner: LocalRunner, project: Path, key_dir: Path, tmp_path: Path
) -> None:
    bundle = make_bundle(project, runner, key_dir, tmp_path, "env:OW_FEATURE_FLAG")
    result = replay_bundle(bundle, project, IgnoresInterventions(StampedRunner(runner)))
    assert result.status is ReplayStatus.DIFFERENT
    assert result.replayed_verdict is Verdict.ORDER_WITNESS_ONLY


def test_a_changed_project_is_not_replayed(
    runner: LocalRunner, project: Path, key_dir: Path, tmp_path: Path
) -> None:
    bundle = make_bundle(project, runner, key_dir, tmp_path, "env:OW_FEATURE_FLAG")
    (project / "conftest.py").write_text("# changed after the verdict\n")

    class Refuses:
        def __getattr__(self, name: str) -> object:
            raise AssertionError("a mismatched project must not be replayed")

    result = replay_bundle(bundle, project, Refuses())  # type: ignore[arg-type]  # deliberately not a runner
    assert result.status is ReplayStatus.PROJECT_MISMATCH
    assert result.report is None


def test_a_stale_verdict_has_nothing_to_replay(
    runner: LocalRunner, project: Path, key_dir: Path, tmp_path: Path
) -> None:
    bundle = make_bundle(project, runner, key_dir, tmp_path, "env:OW_FEATURE_FLAG", stale=True)
    assert bundle.signed.statement.verdict is Verdict.STALE
    result = replay_bundle(bundle, project, StampedRunner(runner))
    assert result.status is ReplayStatus.NOTHING_TO_REPLAY
