"""The locked evaluation set: which incidents it holds, and what must stay true of them.

The set is locked by digest. ``problems`` re-derives everything the lock says from
the files it names, so a changed incident, a repository on two sides of the split
or a recipe for another revision shows up before any policy runs. See ADR 0023.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator

from orderwitness.curation.controls import ControlKind
from orderwitness.curation.screening import repository_key
from orderwitness.models.base import StrictModel
from orderwitness.models.incident import IncidentManifest, RepositoryUrl
from orderwitness.reproduce import Recipe

POSITIVES = 24
CONTROLS_PER_KIND = 4


class Label(StrEnum):
    POSITIVE = "positive"
    """The victim passes alone and fails at the end of the order, with the reported signature."""
    CONTROL = "control"
    """The order does not support the reported failure, so only inconclusive is correct."""


class LockedIncident(StrictModel):
    incident: str = Field(pattern=r"^(public|locked/controls)/[A-Za-z0-9._-]+\.json$")
    """Path of the manifest under ``benchmark/``."""
    label: Label
    control: ControlKind | None = None
    repository: RepositoryUrl
    recipe: str = Field(pattern=r"^[A-Za-z0-9._-]+$")
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    """``IncidentManifest.digest()``: SHA-256 of the manifest's canonical JSON."""

    @model_validator(mode="after")
    def _check_label(self) -> Self:
        if (self.control is not None) is not (self.label is Label.CONTROL):
            raise ValueError("a control names its kind, and a positive names none")
        return self

    @property
    def project(self) -> str:
        """The repository, however its URL is spelled. The split is by repository, not revision."""
        return repository_key(self.repository, "")[0]


class LockedSet(StrictModel):
    schema_version: Literal[1]
    incidents: tuple[LockedIncident, ...]

    @model_validator(mode="after")
    def _check_shape(self) -> Self:
        kinds = Counter(i.control.value if i.control else "positive" for i in self.incidents)
        expected = {"positive": POSITIVES} | {k.value: CONTROLS_PER_KIND for k in ControlKind}
        if kinds != expected:
            raise ValueError(f"the set needs {expected}, and holds {dict(kinds)}")
        repeated = [p for p, n in Counter(i.project for i in self.incidents).items() if n > 1]
        if repeated:
            raise ValueError(f"repositories with more than one incident: {', '.join(repeated)}")
        return self


def problems(locked: LockedSet, repo: Path) -> Iterator[str]:
    """Everything in ``repo`` that no longer agrees with the lock."""
    benchmark = repo / "benchmark"
    inside = {entry.project: entry.incident for entry in locked.incidents}
    for entry in locked.incidents:
        path = benchmark / entry.incident
        if not path.is_file():
            yield f"{entry.incident}: missing"
            continue
        manifest = IncidentManifest.model_validate_json(path.read_bytes())
        if manifest.digest() != entry.digest:
            yield f"{entry.incident}: changed since it was locked"
        if manifest.repository != entry.repository:
            yield f"{entry.incident}: is about {manifest.repository}, not {entry.repository}"
        directory = repo / "recipes" / entry.recipe
        if not (directory / "source.json").is_file():
            yield f"{entry.incident}: no recipe named {entry.recipe}"
            continue
        recipe = Recipe.load(directory)
        if repository_key(recipe.repository, recipe.revision) != repository_key(
            manifest.repository, manifest.revision
        ):
            yield f"{entry.incident}: recipe {entry.recipe} builds another repository or revision"
    for path in sorted(
        [*benchmark.glob("public/*.json"), *benchmark.glob("locked/controls/*.json")]
    ):
        name = path.relative_to(benchmark).as_posix()
        manifest = IncidentManifest.model_validate_json(path.read_bytes())
        owner = inside.get(repository_key(manifest.repository, "")[0])
        if owner is not None and owner != name:
            yield f"{name}: shares its repository with the locked {owner}"
        if owner is None and name.startswith("locked/"):
            yield f"{name}: is not in the lock"
