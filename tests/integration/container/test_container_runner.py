import textwrap
from pathlib import Path

import pytest

from orderwitness.models import Outcome, StateHandle
from orderwitness.sandbox import ContainerRunner, ContainerRunnerError, Intervention
from tests.integration.container.conftest import leftover_containers
from tests.integration.projects import (
    ATTR_POLLUTER,
    ATTR_VICTIM,
    POLLUTER,
    UNRELATED,
    VICTIM,
    VICTIM_LOCATION,
)

pytestmark = pytest.mark.container


def test_victim_alone_passes_and_the_image_is_recorded(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    receipt = container_runner.run(env_polluter, [VICTIM])
    assert receipt.completed, receipt.output_tail
    assert receipt.exit_code == 0
    assert receipt.actual_order == (VICTIM,)
    assert [p.outcome for p in receipt.phases(VICTIM)] == [Outcome.PASSED] * 3
    assert receipt.image is not None
    assert receipt.image.startswith("sha256:")


def test_polluter_then_victim_reproduces_the_failure(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    receipt = container_runner.run(env_polluter, [POLLUTER, UNRELATED, VICTIM])
    assert receipt.completed, receipt.output_tail
    assert receipt.actual_order == (POLLUTER, UNRELATED, VICTIM)
    (failed,) = [p for p in receipt.phases(VICTIM) if p.outcome is Outcome.FAILED]
    assert failed.signature is not None
    assert failed.signature.location == VICTIM_LOCATION


def test_each_run_starts_from_a_fresh_container(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    container_runner.run(env_polluter, [POLLUTER])
    assert container_runner.run(env_polluter, [VICTIM]).exit_code == 0


def test_drift_is_reported(container_runner: ContainerRunner, env_polluter: Path) -> None:
    receipt = container_runner.run(env_polluter, [VICTIM, "test_settings.py::test_removed"])
    assert receipt.exit_code == 4
    assert receipt.collection is not None
    assert receipt.collection.missing == ("test_settings.py::test_removed",)


def test_runs_leave_no_container_behind(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    container_runner.run(env_polluter, [VICTIM])
    assert leftover_containers() == []


def test_timeout_kills_and_removes_the_container(guest_image: str, tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    source = "import time\n\ndef test_hangs():\n    time.sleep(120)\n"
    (project / "test_hang.py").write_text(textwrap.dedent(source))
    runner = ContainerRunner(image=guest_image, timeout_s=8.0)

    receipt = runner.run(project, ["test_hang.py::test_hangs"])

    assert receipt.timed_out
    assert receipt.exit_code is None
    assert receipt.actual_order == ("test_hang.py::test_hangs",)
    assert leftover_containers() == []


def test_a_missing_image_is_an_infrastructure_error(guest_image: str, env_polluter: Path) -> None:
    runner = ContainerRunner(image="orderwitness-guest:does-not-exist")
    with pytest.raises(ContainerRunnerError, match="not available locally"):
        runner.run(env_polluter, [VICTIM])


def test_collects_node_ids_inside_the_container(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    result = container_runner.collect(env_polluter)
    assert result.complete, result.output_tail
    assert result.nodeids == (POLLUTER, UNRELATED, VICTIM)
    assert result.image is not None


def test_declared_project_environment_reaches_tests_in_the_container(
    guest_image: str, tmp_path: Path
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "test_setting.py").write_text(
        'import os\n\ndef test_reads():\n    assert os.environ.get("FIXTURE_SETTING") == "on"\n'
    )
    runner = ContainerRunner(image=guest_image, project_environment={"FIXTURE_SETTING": "on"})
    assert runner.run(project, ["test_setting.py::test_reads"]).exit_code == 0


def test_restore_and_transfer_run_inside_containers(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    flag = StateHandle.parse("env:OW_FEATURE_FLAG")
    restored = container_runner.run(
        env_polluter, [POLLUTER, VICTIM], Intervention("restore", flag, VICTIM)
    )
    assert restored.exit_code == 0, restored.output_tail
    donor, state = container_runner.capture(env_polluter, [POLLUTER], flag, POLLUTER)
    assert donor.exit_code == 0
    assert state is not None
    assert state.present
    receiver = container_runner.run(
        env_polluter, [VICTIM], Intervention("transfer", flag, VICTIM, state)
    )
    assert receiver.exit_code == 1


def test_an_attribute_is_restored_in_place_and_transferred_inside_containers(
    container_runner: ContainerRunner, attr_polluter: Path
) -> None:
    settings = StateHandle.parse("attr:shared:SETTINGS")
    restored = container_runner.run(
        attr_polluter, [ATTR_POLLUTER, ATTR_VICTIM], Intervention("restore", settings, ATTR_VICTIM)
    )
    assert restored.exit_code == 0, restored.output_tail
    assert [(e.kind, e.changed) for e in restored.interventions] == [("attr", True)]
    donor, state = container_runner.capture(attr_polluter, [ATTR_POLLUTER], settings, ATTR_POLLUTER)
    assert donor.exit_code == 0
    assert state is not None
    assert state.present
    receiver = container_runner.run(
        attr_polluter, [ATTR_VICTIM], Intervention("transfer", settings, ATTR_VICTIM, state)
    )
    assert receiver.exit_code == 1


def test_an_observed_pair_names_the_changed_attributes_inside_containers(
    container_runner: ContainerRunner, attr_polluter: Path
) -> None:
    receipt = container_runner.run(attr_polluter, [ATTR_POLLUTER, ATTR_VICTIM], observe=ATTR_VICTIM)
    assert receipt.exit_code == 1, receipt.output_tail
    observation = receipt.observation
    assert observation is not None
    assert observation.changed == ("shared:OTHER", "shared:SETTINGS", "test_shared:SETTINGS")


@pytest.mark.parametrize(("declared", "exit_code"), [(("ow-greeter==1.4",), 0), ((), 1)])
def test_a_declared_package_is_seen_as_installed_in_the_container(
    guest_image: str, tmp_path: Path, declared: tuple[str, ...], exit_code: int
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "test_itself.py").write_text(
        "from importlib.metadata import version\n\n\n"
        'def test_version():\n    assert version("ow-greeter") == "1.4"\n'
    )
    runner = ContainerRunner(image=guest_image, distributions=declared)
    receipt = runner.run(project, ["test_itself.py::test_version"])
    assert receipt.exit_code == exit_code, receipt.output_tail
