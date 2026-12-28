"""Every terminal outcome, end to end, on our own fixture projects in containers (#205).

Each case is reached the way a user reaches it. Jobs run the fixed policy with no model, a claim
goes to the independent verifier with a throwaway key, and a signed verdict is exported and
replayed. The abstentions close inconclusive, and a parallel run gives no incident at all.
"""

import json
from pathlib import Path

import pytest

from orderwitness.cli import main as ow
from orderwitness.controller.job import JobReport
from orderwitness.models import Verdict
from orderwitness.verifier.cli import main as verifier
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, generate_key
from orderwitness.verifier.manifest import check_verdict
from orderwitness.verifier.signing import load_public_key
from tests.conftest import GuestInterpreter
from tests.integration.container.test_verifier_in_container import dissent
from tests.integration.intake.test_capture import record_the_whole_suite
from tests.integration.projects import (
    ATTR_POLLUTER,
    ATTR_VICTIM,
    ATTR_VICTIM_LOCATION,
    POLLUTER,
    TWO_POLLUTER,
    TWO_VICTIM,
    TWO_VICTIM_LOCATION,
    UNRELATED,
    VICTIM,
    VICTIM_LOCATION,
)

pytestmark = pytest.mark.container

REVISION = "c" * 40


def write_incident(path: Path, name: str, order: list[str], location: str) -> Path:
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "repository": f"https://example.invalid/fixtures/{name}",
                "revision": REVISION,
                "runner": {"python_version": "3.12", "pytest_version": "9.2.0"},
                "order": order,
                "victim": order[-1],
                "signature": {
                    "phase": "call",
                    "exception_type": "builtins.AssertionError",
                    "location": location,
                },
            }
        )
    )
    return path


def investigate(project: Path, image: str, incident: Path, work: Path, *more: str) -> JobReport:
    """Run the incident as a job with the fixed policy; the report, whatever the exit status."""
    report = work / "report.json"
    ow(
        [
            "investigate",
            f"--project={project}",
            f"--container={image}",
            f"--incident={incident}",
            f"--ledger={work / 'ledger.db'}",
            f"--json={report}",
            *more,
        ]
    )
    return JobReport.model_validate_json(report.read_text())


def handle_of(job: JobReport) -> str:
    assert job.submission is not None
    assert job.submission.handle is not None
    return f"{job.submission.handle.kind}:{job.submission.handle.name}"


def no_model_was_asked(job: JobReport) -> None:
    assert job.model_id is None
    assert job.decisions_paid == job.spent.decisions == 0
    assert job.spent.input_tokens == job.spent.output_tokens == 0


def verify(key_dir: Path, candidate: Path, project: Path, verdict: Path) -> int:
    args = [f"--key-dir={key_dir}", f"--candidate={candidate}", f"--project={project}"]
    return verifier(["verify", *args, f"--out={verdict}"])


def export_and_replay(verdict: Path, public: Path, project: Path, bundle: Path) -> str:
    assert ow(["export", f"--verdict={verdict}", f"--public-key={public}", f"--out={bundle}"]) == 0
    replay = ["replay", str(bundle / "manifest.json"), f"--project={project}"]
    assert ow([*replay, f"--public-key={public}"]) == 0
    return str(bundle)


def test_a_recorded_red_run_ends_as_a_signed_mechanism_replayed_without_a_model(
    guest: GuestInterpreter,
    guest_image: str,
    env_polluter: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    events, incident = tmp_path / "events.jsonl", tmp_path / "incident.json"
    assert record_the_whole_suite(guest, env_polluter, events) == 1
    capture = [f"--events={events}", "--repository=https://example.invalid/fixtures/env"]
    assert ow(["capture", *capture, f"--revision={REVISION}", f"--out={incident}"]) == 0

    candidate = tmp_path / "candidate.json"
    job = investigate(env_polluter, guest_image, incident, tmp_path, f"--candidate={candidate}")
    assert job.submission is not None
    assert (job.submission.polluter, job.submission.victim) == (POLLUTER, VICTIM)
    assert handle_of(job) == "env:OW_FEATURE_FLAG"
    assert job.decided_by == "policy"
    no_model_was_asked(job)

    key_dir, verdict = tmp_path / "keys", tmp_path / "verdict.json"
    generate_key(key_dir)
    assert verify(key_dir, candidate, env_polluter, verdict) == 0, dissent(verdict)
    public = key_dir / PUBLIC_KEY_FILE
    statement = check_verdict(verdict.read_text(), load_public_key(public.read_bytes())).statement
    assert statement.verdict is Verdict.MECHANISM_SUPPORTED
    assert statement.report is not None
    assert len(statement.report.trials) == 15
    assert ow(["check", f"--verdict={verdict}", f"--public-key={public}"]) == 0

    capsys.readouterr()
    export_and_replay(verdict, public, env_polluter, tmp_path / "bundle")
    assert "replay: REPRODUCED" in capsys.readouterr().out

    again = investigate(env_polluter, guest_image, incident, tmp_path, "--replay")
    assert again.submission == job.submission
    assert again.probes_paid == again.decisions_paid == 0


def test_a_recorded_run_of_a_src_package_ends_as_a_signed_mechanism(
    guest: GuestInterpreter, guest_image: str, src_layout: Path, tmp_path: Path
) -> None:
    """The recorded source root reaches the job, the verifier and the offline replay (#228)."""
    events, incident = tmp_path / "events.jsonl", tmp_path / "incident.json"
    assert record_the_whole_suite(guest, src_layout, events, "src") == 1
    capture = [f"--events={events}", "--repository=https://example.invalid/fixtures/src"]
    assert ow(["capture", *capture, f"--revision={REVISION}", f"--out={incident}"]) == 0

    candidate = tmp_path / "candidate.json"
    job = investigate(src_layout, guest_image, incident, tmp_path, f"--candidate={candidate}")
    assert handle_of(job) == "env:OW_GREETING_STYLE"
    no_model_was_asked(job)

    key_dir, verdict = tmp_path / "keys", tmp_path / "verdict.json"
    generate_key(key_dir)
    assert verify(key_dir, candidate, src_layout, verdict) == 0, dissent(verdict)
    public = key_dir / PUBLIC_KEY_FILE
    statement = check_verdict(verdict.read_text(), load_public_key(public.read_bytes())).statement
    assert statement.candidate.incident.runner.source_roots == ("src",)
    export_and_replay(verdict, public, src_layout, tmp_path / "bundle")


def test_a_claim_whose_transfer_fails_is_signed_as_an_order_witness_only_and_replays(
    guest_image: str, two_channels: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = [TWO_POLLUTER, TWO_VICTIM]
    incident = write_incident(
        tmp_path / "incident.json", "two_channels", order, TWO_VICTIM_LOCATION
    )
    candidate = tmp_path / "candidate.json"
    job = investigate(two_channels, guest_image, incident, tmp_path, f"--candidate={candidate}")
    assert handle_of(job) == "env:OW_MODE"
    no_model_was_asked(job)

    key_dir, verdict = tmp_path / "keys", tmp_path / "verdict.json"
    generate_key(key_dir)
    assert verify(key_dir, candidate, two_channels, verdict) == 1
    assert "verifier: ORDER WITNESS ONLY" in capsys.readouterr().out
    public = key_dir / PUBLIC_KEY_FILE
    statement = check_verdict(verdict.read_text(), load_public_key(public.read_bytes())).statement
    assert statement.verdict is Verdict.ORDER_WITNESS_ONLY
    assert statement.report is not None
    transfers = [t for t in statement.report.trials if t.recipe.value == "transfer"]
    assert [t.observation.result.value for t in transfers] == ["pass"] * 3

    export_and_replay(verdict, public, two_channels, tmp_path / "bundle")
    assert "replay: REPRODUCED" in capsys.readouterr().out


def test_a_failed_prediction_changes_the_next_probe(
    guest_image: str, attr_polluter: Path, tmp_path: Path
) -> None:
    order = [ATTR_POLLUTER, ATTR_VICTIM]
    incident = write_incident(
        tmp_path / "incident.json", "attr_polluter", order, ATTR_VICTIM_LOCATION
    )
    job = investigate(attr_polluter, guest_image, incident, tmp_path)
    restores = [step for step in job.steps if '"recipe":"restore"' in step]
    assert len(restores) == 2
    first, second = restores
    assert "rescues the victim" in first
    assert '"outcome":"target_fail"' in first
    assert '"outcome":"pass"' in second
    assert handle_of(job) == "attr:shared:SETTINGS"
    no_model_was_asked(job)


@pytest.mark.parametrize(
    ("order", "location"),
    [
        pytest.param([UNRELATED, VICTIM], VICTIM_LOCATION, id="the order passes"),
        pytest.param([POLLUTER, UNRELATED, VICTIM], "test_settings.py:9", id="another signature"),
    ],
)
def test_an_incident_that_does_not_reproduce_closes_inconclusive_and_replays_for_free(
    guest_image: str, env_polluter: Path, tmp_path: Path, order: list[str], location: str
) -> None:
    incident = write_incident(tmp_path / "incident.json", "env_polluter", order, location)
    job = investigate(env_polluter, guest_image, incident, tmp_path)
    assert job.submission is None
    assert job.verdict is Verdict.INCONCLUSIVE
    assert job.stop == "not_reproducible"
    no_model_was_asked(job)

    again = investigate(env_polluter, guest_image, incident, tmp_path, "--replay")
    assert (again.verdict, again.stop) == (job.verdict, job.stop)
    assert again.probes_paid == again.decisions_paid == 0


def test_a_stream_two_sessions_wrote_gives_no_incident(
    guest: GuestInterpreter, env_polluter: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second = tmp_path / "first.jsonl", tmp_path / "second.jsonl"
    assert record_the_whole_suite(guest, env_polluter, first) == 1
    assert record_the_whole_suite(guest, env_polluter, second) == 1
    events = tmp_path / "events.jsonl"
    events.write_bytes(first.read_bytes() + second.read_bytes())
    incident = tmp_path / "incident.json"
    capture = [f"--events={events}", "--repository=https://example.invalid/fixtures/env"]
    assert ow(["capture", *capture, f"--revision={REVISION}", f"--out={incident}"]) == 1
    assert "missing_worker_order" in capsys.readouterr().out
    assert not incident.exists()
