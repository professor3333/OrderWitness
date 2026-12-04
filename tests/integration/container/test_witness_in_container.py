import json
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.models import FailureSignature, Phase, ProbeResult, StateHandle, Verdict
from orderwitness.probe.mechanism import verify_mechanism
from orderwitness.probe.search import SearchStatus, search_polluter
from orderwitness.probe.witness import Recipe, WitnessReport, check_order_witness
from orderwitness.sandbox import ContainerRunner
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION

pytestmark = pytest.mark.container

TARGET = FailureSignature(
    phase=Phase.CALL, exception_type="builtins.AssertionError", location=VICTIM_LOCATION
)


def test_order_witness_is_established_inside_containers(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    report = check_order_witness(container_runner, env_polluter, POLLUTER, VICTIM, TARGET, seed=301)
    assert report.established
    assert report.results(Recipe.PAIR) == (ProbeResult.TARGET_FAIL,) * 3
    (image,) = {trial.image for trial in report.trials}
    assert image is not None
    assert image.startswith("sha256:")


def write_incident(path: Path) -> Path:
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repository": "https://example.invalid/fixtures/env_polluter",
                "revision": "0" * 40,
                "runner": {"python_version": "3.12", "pytest_version": "9.2.0", "hash_seed": "0"},
                "order": [POLLUTER, UNRELATED, VICTIM],
                "victim": VICTIM,
                "signature": TARGET.model_dump(mode="json"),
            }
        )
    )
    return path


def cli_args(project: Path, incident: Path, image: str) -> list[str]:
    return [
        "witness",
        f"--project={project}",
        f"--incident={incident}",
        f"--polluter={POLLUTER}",
        f"--container={image}",
    ]


def test_cli_runs_the_witness_in_containers(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = write_incident(tmp_path / "incident.json")
    report_path = tmp_path / "report.json"
    code = main([*cli_args(env_polluter, incident, guest_image), f"--json={report_path}"])
    assert code == 0
    out = capsys.readouterr().out
    assert "order witness: ESTABLISHED" in out
    assert "runner: container sha256:" in out
    report = WitnessReport.model_validate_json(report_path.read_text())
    assert all(trial.image is not None for trial in report.trials)


def test_cli_reports_a_missing_image_as_an_infrastructure_failure(
    guest_image: str, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = write_incident(tmp_path / "incident.json")
    code = main(cli_args(env_polluter, incident, "orderwitness-guest:does-not-exist"))
    assert code == 3
    assert "replay infrastructure failed" in capsys.readouterr().err


def test_mechanism_is_supported_inside_containers(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    report = verify_mechanism(
        container_runner,
        env_polluter,
        POLLUTER,
        VICTIM,
        TARGET,
        StateHandle.parse("env:OW_FEATURE_FLAG"),
        seed=301,
    )
    assert report.verdict is Verdict.MECHANISM_SUPPORTED
    assert {trial.image for trial in report.trials} != {None}


def test_search_finds_the_polluter_inside_containers(
    container_runner: ContainerRunner, env_polluter: Path
) -> None:
    report = search_polluter(container_runner, env_polluter, [POLLUTER, UNRELATED, VICTIM], TARGET)
    assert report.status is SearchStatus.POLLUTER_FOUND
    assert report.polluter == POLLUTER
    assert all(probe.image is not None for probe in report.probes)
