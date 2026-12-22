"""Admitting a captured delivery as a job, on its repository's approved image (ADR 0037).

The incident and the commit's snapshot come from the ledger and the files beside it, each
checked against its recorded digest. The image is the one the owner's profile approves for the
repository, and it is used only if the commit left every dependency file the image was built
from as it was.
"""

from __future__ import annotations

import hashlib
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pydantic import Field, field_validator, model_validator

from orderwitness.intake.fetch import Stores
from orderwitness.intake.snapshot import snapshot_root
from orderwitness.intake.webhook import IntakeConfigError
from orderwitness.ledger.records import (
    REPOSITORY_NAME_PATTERN,
    Delivery,
    FetchCode,
    IntakeCode,
    SnapshotCode,
)
from orderwitness.ledger.store import Ledger
from orderwitness.models.base import StrictModel
from orderwitness.models.incident import IncidentManifest
from orderwitness.tree import tree_digest

IMAGE_ID_PATTERN = r"^sha256:[0-9a-f]{64}$"


class Project(StrictModel):
    """The image the owner approved for one repository, and what it was built from."""

    repository_id: int = Field(ge=1)
    repository: str = Field(pattern=REPOSITORY_NAME_PATTERN)
    image: str = Field(pattern=IMAGE_ID_PATTERN)
    """The image's content ID, which changes whenever the image is rebuilt; never a tag."""
    dependencies: dict[str, str] = Field(min_length=1)
    """Each file the image's dependencies were built from, by path in the tree, and its SHA-256."""

    @field_validator("dependencies")
    @classmethod
    def _plain_paths_and_digests(cls, value: dict[str, str]) -> dict[str, str]:
        for path, sha256 in value.items():
            parts = path.split("/")
            if path.startswith("/") or any(part in ("", ".", "..") for part in parts):
                raise ValueError(f"{path!r} is not a plain path inside the tree")
            if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
                raise ValueError(f"the digest of {path!r} is not a SHA-256 in hex")
        return value


class Profiles(StrictModel):
    """The owner's approved images, one per repository."""

    projects: tuple[Project, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _each_repository_once(self) -> Self:
        ids = [project.repository_id for project in self.projects]
        if len(ids) != len(set(ids)):
            raise ValueError("a repository is listed twice")
        return self

    def approved(self, repository_id: int) -> Project | None:
        return next((p for p in self.projects if p.repository_id == repository_id), None)

    @classmethod
    def load(cls, path: Path) -> Profiles:
        try:
            return cls.model_validate_json(path.read_bytes())
        except (OSError, ValueError) as error:
            raise IntakeConfigError(f"the profiles {path} cannot be used: {error}") from error


class AdmissionError(Exception):
    """The delivery cannot run as a job yet; nothing was admitted or recorded."""


@dataclass(frozen=True)
class Admitted:
    delivery: Delivery
    incident: Path
    project: Path
    tree_sha256: str
    image: str


def admit_delivery(
    ledger: Ledger, ledger_path: Path, delivery_id: str, profiles: Profiles
) -> Admitted:
    """Everything a job needs for one captured delivery, each checked against its record."""
    recorded = [
        d
        for d in ledger.deliveries()
        if d.delivery_id == delivery_id and d.code is IntakeCode.RECORDED
    ]
    if len(recorded) != 1:
        raise AdmissionError(f"the ledger recorded no failed run from delivery {delivery_id}")
    (delivery,) = recorded
    if delivery.repository_id is None or delivery.sha is None:
        raise AdmissionError(f"delivery {delivery_id} names no commit")
    fetched = ledger.fetch(delivery.installation, delivery_id)
    if fetched is None:
        raise AdmissionError(f"delivery {delivery_id} has not been fetched: run ow fetch")
    if fetched.code is not FetchCode.CAPTURED or fetched.incident_digest is None:
        raise AdmissionError(
            f"delivery {delivery_id} gave no incident: {fetched.code}: {fetched.reason}"
        )
    incident = Stores.beside(ledger_path).incident(fetched.incident_digest)
    _check_file(incident, fetched.incident_digest, "the incident file")
    commit = f"commit {delivery.sha[:12]}"
    taken = ledger.snapshot(delivery.repository_id, delivery.sha)
    if taken is None or taken.code is SnapshotCode.REFUSED:
        raise AdmissionError(f"{commit} has no snapshot yet: run ow snapshot")
    if taken.tree_sha256 is None:
        raise AdmissionError(f"{commit} cannot be snapshotted: {taken.code}: {taken.reason}")
    tree = snapshot_root(ledger_path) / taken.tree_sha256
    if not tree.is_dir():
        raise AdmissionError(f"the snapshot of {commit} is missing: run ow snapshot to restore it")
    found = tree_digest(tree)
    if (found.sha256, found.files) != (taken.tree_sha256, taken.files):
        raise AdmissionError(f"the snapshot of {commit} has changed since it was taken")
    project = profiles.approved(delivery.repository_id)
    if project is None:
        raise AdmissionError(
            f"no profile approves an image for repository {delivery.repository_id}"
        )
    named = IncidentManifest.model_validate_json(incident.read_bytes()).repository
    if named.lower().rstrip("/") != f"https://github.com/{project.repository}".lower():
        raise AdmissionError(
            f"the profile for repository {delivery.repository_id} names {project.repository},"
            f" but the incident is from {named}"
        )
    for path, sha256 in sorted(project.dependencies.items()):
        _check_dependency(tree / path, sha256, path, commit)
    return Admitted(delivery, incident, tree, taken.tree_sha256, project.image)


def _check_file(path: Path, sha256: str, what: str) -> None:
    try:
        content = path.read_bytes()
    except OSError as error:
        raise AdmissionError(f"{what} {path} cannot be read: {error}") from error
    if hashlib.sha256(content).hexdigest() != sha256:
        raise AdmissionError(f"{what} {path} no longer has its recorded digest")


def _check_dependency(path: Path, sha256: str, name: str, commit: str) -> None:
    try:
        mode = path.lstat().st_mode
    except OSError as error:
        raise AdmissionError(
            f"{commit} has no {name}, which the image was built from: build and approve an image"
            " for it"
        ) from error
    if not stat.S_ISREG(mode) or hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
        raise AdmissionError(
            f"{commit} changed {name} since the image was approved: build and approve an image"
            " for it"
        )
