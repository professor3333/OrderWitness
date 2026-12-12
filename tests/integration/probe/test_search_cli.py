import json
from pathlib import Path
from typing import Any

import pytest

from orderwitness.cli import main
from orderwitness.probe.search import SearchReport
from tests.conftest import GuestInterpreter
from tests.integration.projects import POLLUTER, UNRELATED, VICTIM, VICTIM_LOCATION


def write_incident(path: Path, order: list[str]) -> Path:
    data: dict[str, Any] = {
        "schema_version": 1,
        "repository": "https://example.invalid/fixtures/env_polluter",
        "revision": "0" * 40,
        "runner": {"python_version": "3.12", "pytest_version": "9.2.0"},
        "order": order,
        "victim": VICTIM,
        "signature": {
            "phase": "call",
            "exception_type": "builtins.AssertionError",
            "location": VICTIM_LOCATION,
        },
    }
    path.write_text(json.dumps(data))
    return path


def search_args(project: Path, incident: Path, guest: GuestInterpreter, *extra: str) -> list[str]:
    return [
        "search",
        f"--project={project}",
        f"--incident={incident}",
        "--unsandboxed-local",
        f"--python={guest.python}",
        *extra,
    ]


def test_search_names_the_polluter_and_the_next_step(
    env_polluter: Path, guest: GuestInterpreter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = write_incident(tmp_path / "incident.json", [UNRELATED, POLLUTER, VICTIM])
    report_path = tmp_path / "search.json"
    assert main([*search_args(env_polluter, incident, guest), f"--json={report_path}"]) == 0
    out = capsys.readouterr().out
    assert "search: POLLUTER FOUND" in out
    assert f"  polluter: {POLLUTER}" in out
    assert f"ow witness --incident {incident} --polluter {POLLUTER}" in out
    assert SearchReport.model_validate_json(report_path.read_text()).polluter == POLLUTER


def test_search_exits_one_when_the_order_does_not_reproduce(
    env_polluter: Path, guest: GuestInterpreter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = write_incident(tmp_path / "incident.json", [UNRELATED, VICTIM])
    assert main(search_args(env_polluter, incident, guest)) == 1
    assert "search: NOT REPRODUCIBLE" in capsys.readouterr().out


def test_search_rejects_a_budget_below_two(
    env_polluter: Path, guest: GuestInterpreter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = write_incident(tmp_path / "incident.json", [POLLUTER, VICTIM])
    assert main(search_args(env_polluter, incident, guest, "--budget=1")) == 2
    assert "--budget must be at least 2" in capsys.readouterr().err


def test_ranked_search_prints_its_hypotheses(
    env_polluter: Path, guest: GuestInterpreter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = write_incident(tmp_path / "incident.json", [UNRELATED, POLLUTER, VICTIM])
    report_path = tmp_path / "search.json"
    args = search_args(env_polluter, incident, guest, "--strategy=ranked", f"--json={report_path}")
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "  strategy: ranked" in out
    assert "  ranking: 1 of 2 predecessors write shared state" in out
    assert "  hypothesis 1: tests that write an environment variable the victim names" in out
    assert "(1 suspect): held" in out
    report = SearchReport.model_validate_json(report_path.read_text())
    assert report.polluter == POLLUTER
    assert len(report.probes) == 3


def test_plain_search_names_its_strategy(
    env_polluter: Path, guest: GuestInterpreter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = write_incident(tmp_path / "incident.json", [UNRELATED, POLLUTER, VICTIM])
    assert main(search_args(env_polluter, incident, guest)) == 0
    assert "  strategy: ddmin" in capsys.readouterr().out


def test_a_search_in_a_ledger_resumes_instead_of_replaying(
    env_polluter: Path, guest: GuestInterpreter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = write_incident(tmp_path / "incident.json", [UNRELATED, POLLUTER, VICTIM])
    ledger = tmp_path / "runs" / "ledger.db"
    first_path, second_path = tmp_path / "first.json", tmp_path / "second.json"
    args = search_args(env_polluter, incident, guest, f"--ledger={ledger}")
    assert main([*args, f"--json={first_path}"]) == 0
    out = capsys.readouterr().out
    first = SearchReport.model_validate_json(first_path.read_text())
    probes = len(first.probes)
    assert f"  polluter: {POLLUTER}" in out
    assert "(new) in " in out
    assert f"    replays paid now: {probes}; reused from receipts: 0" in out
    assert f"    spent: {probes} of 24 replays" in out
    assert len(list((tmp_path / "runs" / "ledger.db.receipts").glob("*.json"))) == probes

    assert main([*args, f"--json={second_path}"]) == 0
    out = capsys.readouterr().out
    second = SearchReport.model_validate_json(second_path.read_text())
    assert "(resumed) in " in out
    assert f"    replays paid now: 0; reused from receipts: {probes}" in out
    assert f"    spent: {probes} of 24 replays" in out
    assert second.polluter == POLLUTER
    assert all(probe.reused for probe in second.probes)
    assert not any(probe.reused for probe in first.probes)


def test_a_file_that_is_not_a_ledger_is_rejected(
    env_polluter: Path, guest: GuestInterpreter, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    incident = write_incident(tmp_path / "incident.json", [UNRELATED, POLLUTER, VICTIM])
    ledger = tmp_path / "ledger.db"
    ledger.write_text("not a database, just some text that is long enough to be read\n" * 20)
    assert main(search_args(env_polluter, incident, guest, f"--ledger={ledger}")) == 2
    assert f"cannot open the ledger {ledger}" in capsys.readouterr().err
