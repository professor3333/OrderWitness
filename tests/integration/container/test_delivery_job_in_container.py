"""From a recorded delivery to a job in containers: fetched, snapshotted, admitted, investigated.

Once step by step, and once by the worker in a single pass."""

import hashlib
import io
import json
import tarfile
from functools import partial
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness import cli
from orderwitness.cli import main
from orderwitness.intake.fetch import Stores, fetch_delivery
from orderwitness.intake.github import API, GitHubApp
from orderwitness.intake.snapshot import snapshot_commit, snapshot_root
from orderwitness.ledger.store import Ledger
from orderwitness.sandbox import ContainerRunner
from tests.conftest import GuestInterpreter
from tests.integration.intake.test_capture import record_the_whole_suite
from tests.integration.projects import FIXTURE_PROJECTS, POLLUTER
from tests.unit.intake.test_fetch import ALLOWED, SHA, GitHub, archive
from tests.unit.intake.test_github import write_key
from tests.unit.intake.test_snapshot import SourceHost
from tests.unit.intake.test_work_command import Both
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_deliveries import FIRST, delivery

pytestmark = pytest.mark.container

REQUIREMENTS = b"pytest==9.2.0\n"


def commit_archive(project: Path) -> bytes:
    """The commit's archive as GitHub serves it: one top directory, the commit in the header."""
    buffer = io.BytesIO()
    with tarfile.open(
        fileobj=buffer, mode="w:gz", format=tarfile.PAX_FORMAT, pax_headers={"comment": SHA}
    ) as made:
        top = tarfile.TarInfo("project-ccccccc")
        top.type = tarfile.DIRTYPE
        top.mode = 0o755
        made.addfile(top)
        files = {p.name: p.read_bytes() for p in sorted(project.iterdir()) if p.is_file()}
        for name, content in (files | {"requirements.txt": REQUIREMENTS}).items():
            info = tarfile.TarInfo(f"project-ccccccc/{name}")
            info.size = len(content)
            info.mode = 0o644
            made.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def test_a_recorded_delivery_runs_as_a_job_on_its_approved_image(
    guest: GuestInterpreter,
    guest_image: str,
    env_polluter: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    events = tmp_path / "events.jsonl"
    assert record_the_whole_suite(guest, env_polluter, events) == 1
    ledger_path = tmp_path / "intake.db"
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with Ledger.open(ledger_path, clock=FakeClock()) as ledger:
        ledger.record_delivery(delivery(sha=SHA))
        (waiting,) = ledger.unfetched()
        github = GitHub(zip=archive(("ow-events.jsonl", events.read_bytes())))
        fetched = fetch_delivery(
            ledger,
            waiting,
            app=GitHubApp("Iv23li", key, transport=github, api=API),
            allowlist=ALLOWED,
            stores=Stores.beside(ledger_path),
        )
        assert fetched.incident_digest is not None, fetched.reason
        host = SourceHost(archive=commit_archive(FIXTURE_PROJECTS / "env_polluter"))
        taken = snapshot_commit(
            ledger,
            waiting,
            app=GitHubApp("Iv23li", key, transport=host, api=API),
            allowlist=ALLOWED,
            root=snapshot_root(ledger_path),
        )
        assert taken.tree_sha256 is not None, taken.reason
    image = ContainerRunner(image=guest_image).image_id()
    profiles = tmp_path / "profiles.json"
    approved = {
        "repository_id": 11,
        "repository": "owner/project",
        "image": image,
        "dependencies": {"requirements.txt": hashlib.sha256(REQUIREMENTS).hexdigest()},
    }
    profiles.write_text(json.dumps({"projects": [approved]}))
    args = [
        "investigate",
        f"--delivery={FIRST}",
        f"--ledger={ledger_path}",
        f"--profiles={profiles}",
    ]

    assert main(args) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0] == (
        f"delivery {FIRST}: commit {SHA[:12]}, tree {taken.tree_sha256[:16]}, image {image[:19]}"
    )
    assert "job submitted a mechanism claim, by the fixed policy" in out
    assert f"  polluter: {POLLUTER}" in out
    assert "  handle:   env:OW_FEATURE_FLAG" in out

    approved["dependencies"] = {"requirements.txt": "0" * 64}
    profiles.write_text(json.dumps({"projects": [approved]}))
    assert main(args) == 2
    assert f"commit {SHA[:12]} changed requirements.txt since the image was approved" in (
        capsys.readouterr().err
    )


def test_the_worker_takes_a_recorded_delivery_to_its_claim_in_one_pass(
    guest: GuestInterpreter,
    guest_image: str,
    env_polluter: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events = tmp_path / "events.jsonl"
    assert record_the_whole_suite(guest, env_polluter, events) == 1
    ledger_path = tmp_path / "intake.db"
    with Ledger.open(ledger_path) as ledger:
        ledger.record_delivery(delivery(sha=SHA))
    github = Both(
        runs=GitHub(zip=archive(("ow-events.jsonl", events.read_bytes()))),
        source=SourceHost(archive=commit_archive(FIXTURE_PROJECTS / "env_polluter")),
    )
    monkeypatch.setattr(cli, "GitHubApp", partial(GitHubApp, transport=github))
    allowlist = tmp_path / "allowlist.json"
    allowlist.write_text(
        json.dumps(
            {"installations": [{"id": 7, "repository_id": 11, "repository": "owner/project"}]}
        )
    )
    profiles = tmp_path / "profiles.json"
    approved = {
        "repository_id": 11,
        "repository": "owner/project",
        "image": ContainerRunner(image=guest_image).image_id(),
        "dependencies": {"requirements.txt": hashlib.sha256(REQUIREMENTS).hexdigest()},
    }
    profiles.write_text(json.dumps({"projects": [approved]}))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    args = [
        "work",
        f"--ledger={ledger_path}",
        f"--allowlist={allowlist}",
        f"--profiles={profiles}",
        "--app-client-id=Iv23li",
        f"--app-key={write_key(tmp_path / 'app.pem', key)}",
    ]

    assert main(args) == 0
    out = capsys.readouterr().out
    assert f"delivery {FIRST}: captured: " in out
    assert f"commit {SHA[:12]} of repository 11: snapshotted" in out
    assert "job submitted a mechanism claim, by the fixed policy" in out
    assert "  handle:   env:OW_FEATURE_FLAG" in out
    with Ledger.read(ledger_path) as reading:
        (run,) = reading.runs()
        assert run.job_key is not None
