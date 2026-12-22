"""Admitting a captured delivery as a job: every input checked, and a stale image refused."""

import hashlib
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness.intake.admit import AdmissionError, Profiles, admit_delivery
from orderwitness.intake.fetch import Stores, fetch_delivery
from orderwitness.intake.github import API, GitHubApp
from orderwitness.intake.snapshot import snapshot_commit, snapshot_root
from orderwitness.intake.webhook import IntakeConfigError
from orderwitness.ledger.store import Ledger
from tests.unit.intake.test_fetch import ALLOWED, GitHub
from tests.unit.intake.test_snapshot import PROJECT, SHA, SourceHost, file, remove_tree, tarball
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_deliveries import FIRST, delivery

REQUIREMENTS = b"pytest==8.3.4 \\\n    --hash=sha256:" + b"0" * 64 + b"\n"
IMAGE = "sha256:" + "a" * 64


def profiles(**changes: Any) -> Profiles:
    project = {
        "repository_id": 11,
        "repository": "owner/project",
        "image": IMAGE,
        "dependencies": {"requirements.txt": hashlib.sha256(REQUIREMENTS).hexdigest()},
    }
    return Profiles.model_validate_json(json.dumps({"projects": [project | changes]}))


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@dataclass
class Intake:
    ledger: Ledger
    path: Path
    key: rsa.RSAPrivateKey

    def app(self, transport: Callable[..., Any]) -> GitHubApp:
        return GitHubApp("Iv23li", self.key, transport=transport, api=API, clock=lambda: 1e9)

    def fetch(self) -> None:
        (waiting,) = self.ledger.unfetched()
        stores = Stores.beside(self.path)
        app = self.app(GitHub())
        fetch_delivery(self.ledger, waiting, app=app, allowlist=ALLOWED, stores=stores)

    def snapshot(self, archive: bytes) -> None:
        (waiting,) = self.ledger.unsnapshotted()
        app = self.app(SourceHost(archive=archive))
        root = snapshot_root(self.path)
        snapshot_commit(self.ledger, waiting, app=app, allowlist=ALLOWED, root=root)

    def admit(self, approved: Profiles | None = None) -> Any:
        return admit_delivery(self.ledger, self.path, FIRST, approved or profiles())


ARCHIVE = tarball(*PROJECT, file("requirements.txt", REQUIREMENTS))


@pytest.fixture
def intake(tmp_path: Path, key: rsa.RSAPrivateKey) -> Iterator[Intake]:
    path = tmp_path / "ledger.db"
    with Ledger.open(path, clock=FakeClock()) as ledger:
        ledger.record_delivery(delivery(sha=SHA))
        yield Intake(ledger, path, key)


@pytest.fixture
def ready(intake: Intake) -> Intake:
    intake.fetch()
    intake.snapshot(ARCHIVE)
    return intake


def test_a_captured_and_snapshotted_delivery_is_admitted_on_its_approved_image(
    ready: Intake,
) -> None:
    admitted = ready.admit()
    assert admitted.delivery.delivery_id == FIRST
    assert admitted.incident.parent == Path(f"{ready.path}.incidents")
    assert admitted.project == snapshot_root(ready.path) / admitted.tree_sha256
    assert (admitted.project / "requirements.txt").read_bytes() == REQUIREMENTS
    assert admitted.image == IMAGE


def test_each_missing_step_is_named(intake: Intake) -> None:
    with pytest.raises(AdmissionError, match="has not been fetched: run ow fetch"):
        intake.admit()
    intake.fetch()
    with pytest.raises(AdmissionError, match="has no snapshot yet: run ow snapshot"):
        intake.admit()
    intake.snapshot(tarball(*PROJECT, comment="d" * 40))
    with pytest.raises(AdmissionError, match="cannot be snapshotted: wrong_commit"):
        intake.admit()


def test_an_unknown_delivery_is_refused(ready: Intake) -> None:
    with pytest.raises(AdmissionError, match="recorded no failed run from delivery other"):
        admit_delivery(ready.ledger, ready.path, "other", profiles())


def test_stored_files_that_no_longer_match_are_refused(ready: Intake) -> None:
    admitted = ready.admit()
    admitted.incident.write_bytes(admitted.incident.read_bytes() + b" ")
    with pytest.raises(AdmissionError, match="no longer has its recorded digest"):
        ready.admit()


def test_a_missing_or_changed_snapshot_is_refused(ready: Intake) -> None:
    tree = ready.admit().project
    tree.chmod(0o755)
    (tree / "extra.py").write_text("x = 2\n")
    with pytest.raises(AdmissionError, match="has changed since it was taken"):
        ready.admit()
    remove_tree(tree)
    with pytest.raises(AdmissionError, match="is missing: run ow snapshot to restore it"):
        ready.admit()


@pytest.mark.parametrize(
    ("approved", "reason"),
    [
        (profiles(repository_id=12), "no profile approves an image for repository 11"),
        (profiles(repository="owner/other"), "names owner/other, but the incident is from"),
        (
            profiles(dependencies={"requirements.txt": "0" * 64}),
            f"commit {SHA[:12]} changed requirements.txt since the image was approved",
        ),
        (
            profiles(dependencies={"requirements.txt": "0" * 64, "constraints.txt": "1" * 64}),
            f"commit {SHA[:12]} has no constraints.txt, which the image was built from",
        ),
        (
            profiles(dependencies={"docs/m.py": hashlib.sha256(b"x = 1\n").hexdigest()}),
            "changed docs/m.py",
        ),
    ],
)
def test_a_repository_without_a_fitting_approved_image_is_refused(
    ready: Intake, approved: Profiles, reason: str
) -> None:
    with pytest.raises(AdmissionError, match=reason):
        ready.admit(approved)


@pytest.mark.parametrize(
    ("project", "reason"),
    [
        ({"image": "orderwitness-guest:project"}, "String should match pattern"),
        ({"dependencies": {}}, "at least 1 item"),
        ({"dependencies": {"../requirements.txt": "0" * 64}}, "not a plain path"),
        ({"dependencies": {"/etc/requirements.txt": "0" * 64}}, "not a plain path"),
        ({"dependencies": {"requirements.txt": "XYZ"}}, "not a SHA-256"),
    ],
)
def test_a_profile_names_an_image_id_and_plain_paths_with_digests(
    tmp_path: Path, project: dict[str, Any], reason: str
) -> None:
    written = {
        "repository_id": 11,
        "repository": "owner/project",
        "image": IMAGE,
        "dependencies": {"requirements.txt": "0" * 64},
    }
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"projects": [written | project]}))
    with pytest.raises(IntakeConfigError, match=reason):
        Profiles.load(path)


def test_a_repository_has_one_profile(tmp_path: Path) -> None:
    one = {
        "repository_id": 11,
        "repository": "o/p",
        "image": IMAGE,
        "dependencies": {"a": "0" * 64},
    }
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"projects": [one, one | {"image": "sha256:" + "b" * 64}]}))
    with pytest.raises(IntakeConfigError, match="a repository is listed twice"):
        Profiles.load(path)
