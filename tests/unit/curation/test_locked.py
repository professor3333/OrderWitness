"""The lock refuses a set of the wrong shape, and notices when the files stop agreeing with it."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from orderwitness.curation.controls import ControlKind
from orderwitness.curation.incident import runner_config
from orderwitness.curation.locked import (
    CONTROLS_PER_KIND,
    POSITIVES,
    Label,
    LockedIncident,
    LockedSet,
    problems,
)
from orderwitness.models.enums import Phase
from orderwitness.models.incident import IncidentManifest
from orderwitness.models.signature import FailureSignature

REVISION = "a" * 40
KINDS = [None] * POSITIVES + [k for k in ControlKind for _ in range(CONTROLS_PER_KIND)]


def manifest(project: str, victim: str = "t.py::test_v") -> IncidentManifest:
    return IncidentManifest(
        schema_version=1,
        repository=f"https://example.invalid/owner/{project}",
        revision=REVISION,
        runner=runner_config("3.8", "7.0.1"),
        order=("t.py::test_p", victim),
        victim=victim,
        signature=FailureSignature(
            phase=Phase.CALL, exception_type="builtins.AssertionError", location="t.py:3"
        ),
    )


def write(repo: Path, incident: str, content: IncidentManifest) -> None:
    path = repo / "benchmark" / incident
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.model_dump_json(indent=2) + "\n")


def write_recipe(repo: Path, name: str, revision: str = REVISION) -> None:
    directory = repo / "recipes" / name
    directory.mkdir(parents=True, exist_ok=True)
    source = {
        "repository": f"https://example.invalid/owner/{name}",
        "revision": revision,
        "archive": {"url": "https://example.invalid/a.tar.gz", "sha256": "0" * 64},
        "tree": {"files": 1, "sha256": "0" * 64},
        "image": {"base": "python:3.8-slim", "tag": f"guest:{name}"},
    }
    (directory / "source.json").write_text(json.dumps(source))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    for index, kind in enumerate(KINDS):
        write(tmp_path, entry(index, kind).incident, manifest(f"p{index}"))
        write_recipe(tmp_path, f"p{index}")
    return tmp_path


def entry(index: int, kind: ControlKind | None) -> LockedIncident:
    return LockedIncident(
        incident=f"{'locked/controls' if kind else 'public'}/p{index}.json",
        label=Label.CONTROL if kind else Label.POSITIVE,
        control=kind,
        repository=f"https://example.invalid/owner/p{index}",
        recipe=f"p{index}",
        digest=manifest(f"p{index}").digest(),
    )


ENTRIES = tuple(entry(index, kind) for index, kind in enumerate(KINDS))
LOCKED = LockedSet(schema_version=1, incidents=ENTRIES)


def test_an_untouched_set_has_no_problems(repo: Path) -> None:
    assert list(problems(LOCKED, repo)) == []


def test_a_set_of_the_wrong_shape_is_refused() -> None:
    with pytest.raises(ValidationError, match="the set needs"):
        LockedSet(schema_version=1, incidents=ENTRIES[1:])
    with pytest.raises(ValidationError, match="the set needs"):
        LockedSet(schema_version=1, incidents=(*ENTRIES[:-1], entry(99, None)))
    respelled = entry(1, None).model_copy(update={"repository": "https://example.invalid/owner/P0"})
    with pytest.raises(ValidationError, match=r"more than one incident: .*owner/p0"):
        LockedSet(schema_version=1, incidents=(ENTRIES[0], respelled, *ENTRIES[2:]))


def test_only_a_control_names_a_kind() -> None:
    for label, kind in ((Label.POSITIVE, ControlKind.FAILS_ALONE), (Label.CONTROL, None)):
        with pytest.raises(ValidationError, match="a control names its kind"):
            LockedIncident.model_validate(
                {**ENTRIES[0].model_dump(), "label": label, "control": kind}
            )


def test_a_changed_or_missing_incident_is_noticed(repo: Path) -> None:
    write(repo, "public/p0.json", manifest("p0", victim="t.py::test_other"))
    (repo / "benchmark" / "public" / "p1.json").unlink()
    assert list(problems(LOCKED, repo)) == [
        "public/p0.json: changed since it was locked",
        "public/p1.json: missing",
    ]


def test_a_repository_on_both_sides_of_the_split_is_noticed(repo: Path) -> None:
    write(repo, "public/development.json", manifest("P0"))
    write(repo, "public/unrelated.json", manifest("elsewhere"))
    write(repo, "locked/controls/extra.json", manifest("extra"))
    assert list(problems(LOCKED, repo)) == [
        "locked/controls/extra.json: is not in the lock",
        "public/development.json: shares its repository with the locked public/p0.json",
    ]


def test_a_recipe_that_is_missing_or_for_another_revision_is_noticed(repo: Path) -> None:
    (repo / "recipes" / "p0" / "source.json").unlink()
    write_recipe(repo, "p1", revision="b" * 40)
    assert list(problems(LOCKED, repo)) == [
        "public/p0.json: no recipe named p0",
        "public/p1.json: recipe p1 builds another repository or revision",
    ]
