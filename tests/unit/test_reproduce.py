import dataclasses
import hashlib
import io
import json
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from orderwitness import reproduce as reproduce_module
from orderwitness.reproduce import (
    Outcome,
    Recipe,
    ReproduceError,
    build_image,
    fetch_source,
    hosted_run,
    load_recipes,
    reproduce,
    table,
)
from orderwitness.tree import tree_digest

REPO = Path(__file__).resolve().parents[2]
FILES = {"README.md": b"demo\n", "pkg/__init__.py": b"", "tests/test_x.py": b"def test_x(): pass\n"}


def make_archive(path: Path, files: dict[str, bytes], top: str = "demo-abc123") -> str:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    path.write_bytes(buffer.getvalue())
    return hashlib.sha256(buffer.getvalue()).hexdigest()


@pytest.fixture
def recipe(tmp_path: Path) -> Recipe:
    archive = tmp_path / "upstream.tar.gz"
    sha = make_archive(archive, FILES)
    expected = tmp_path / "expected"
    for name, data in FILES.items():
        (expected / name).parent.mkdir(parents=True, exist_ok=True)
        (expected / name).write_bytes(data)
    digest = tree_digest(expected)
    return Recipe(
        name="demo",
        directory=tmp_path / "recipes" / "demo",
        repository="https://example.invalid/owner/demo",
        revision="a" * 40,
        archive_url=archive.as_uri(),
        archive_sha256=sha,
        tree_sha256=digest.sha256,
        tree_files=digest.files,
        base_image="python:3.8-slim@sha256:" + "b" * 64,
        tag="orderwitness-guest:demo",
        platform=None,
    )


def test_every_published_recipe_loads() -> None:
    recipes = load_recipes(REPO / "recipes")
    assert "https://github.com/naorlivne/parse_it" in recipes
    assert recipes["https://github.com/scikit-hep/scikit-hep"].platform == "linux/amd64"
    assert all(r.archive_url.startswith("https://codeload.github.com/") for r in recipes.values())


def test_a_verified_source_is_extracted_without_its_top_directory(
    recipe: Recipe, tmp_path: Path
) -> None:
    workspaces = tmp_path / "workspaces"
    project = fetch_source(recipe, workspaces)
    assert project == workspaces / "demo"
    assert (project / "tests" / "test_x.py").read_bytes() == FILES["tests/test_x.py"]
    assert fetch_source(recipe, workspaces) == project


def test_a_wrong_archive_digest_is_refused_and_discarded(recipe: Recipe, tmp_path: Path) -> None:
    workspaces = tmp_path / "workspaces"
    bad = dataclasses.replace(recipe, archive_sha256="0" * 64)
    with pytest.raises(ReproduceError, match="archive SHA-256"):
        fetch_source(bad, workspaces)
    assert not (workspaces / "demo").exists()
    assert not list((workspaces / "archives").glob("*.tar.gz"))


def test_a_wrong_tree_is_never_put_in_place(recipe: Recipe, tmp_path: Path) -> None:
    bad = dataclasses.replace(recipe, tree_sha256="0" * 64)
    with pytest.raises(ReproduceError, match="tree digest"):
        fetch_source(bad, tmp_path / "workspaces")
    assert not (tmp_path / "workspaces" / "demo").exists()


def test_archives_that_escape_or_insecure_urls_are_refused(recipe: Recipe, tmp_path: Path) -> None:
    evil = tmp_path / "evil.tar.gz"
    sha = make_archive(evil, {"../../escaped.txt": b"x"})
    escaping = dataclasses.replace(recipe, archive_url=evil.as_uri(), archive_sha256=sha)
    with pytest.raises(ReproduceError, match="unsafe archive member"):
        fetch_source(escaping, tmp_path / "w1")
    assert not (tmp_path / "escaped.txt").exists()
    plain_http = dataclasses.replace(recipe, archive_url="http://example.invalid/a.tar.gz")
    with pytest.raises(ReproduceError, match="refusing to download"):
        fetch_source(plain_http, tmp_path / "w2")


def test_unprepared_sources_are_reported_and_nothing_is_replayed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reproduce_module, "engine_version", lambda: "29.8.2")
    repo = tmp_path / "repo"
    shutil.copytree(REPO / "results" / "bundles", repo / "results" / "bundles")
    shutil.copytree(REPO / "results" / "signed", repo / "results" / "signed")
    shutil.copytree(REPO / "recipes" / "parse_it", repo / "recipes" / "parse_it")
    source = repo / "recipes" / "parse_it" / "source.json"
    source.write_text(source.read_text().replace("https://codeload", "http://codeload"))
    built: list[str] = []
    outcomes = reproduce(
        repo,
        workspaces=tmp_path / "ws",
        out=tmp_path / "out",
        build=lambda r: built.append(r.name),
        log=lambda _m: None,
    )
    by_status = {o.bundle: o.status for o in outcomes}
    assert by_status["parse_it-claim-TEST_ENV"] == "not_prepared"
    assert by_status["parse_it-control-test_env"] == "not_prepared"
    assert by_status["identixone-python-claim-IDENTIXONE_VERSION"] == "skipped"
    assert built == []
    summary = json.loads((tmp_path / "out" / "summary.json").read_text())
    assert summary["machine"]["engine"] == "29.8.2"
    published = [p for p in (REPO / "results" / "bundles").iterdir() if p.is_dir()]
    without_recipe = [p.name for p in published if not p.name.startswith("parse_it")]
    assert all(by_status[name] == "skipped" for name in without_recipe)
    rendered = table(outcomes)
    assert f"reproduced 0 of {len(published)} bundles" in rendered
    assert "no recipe for this repository" in rendered


def test_a_github_hosted_run_is_named_and_nothing_else_is() -> None:
    environ = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_REPOSITORY": "owner/OrderWitness",
        "GITHUB_RUN_ID": "123",
        "GITHUB_SHA": "a" * 40,
        "ImageOS": "ubuntu24",
        "ImageVersion": "20261201.1",
    }
    assert hosted_run(environ) == {
        "provider": "github-actions",
        "image": "ubuntu24 20261201.1",
        "commit": "a" * 40,
        "run": "https://github.com/owner/OrderWitness/actions/runs/123",
    }
    assert hosted_run({}) is None
    assert hosted_run({"GITHUB_ACTIONS": "false"}) is None


def test_the_table_keeps_long_bundle_names_apart_from_the_verdicts() -> None:
    name = "django-hug-claim-djhug.settings-Settings._Settings__shared_state"
    row = table([Outcome(name, "mechanism_supported", "mechanism_supported", "reproduced", True)])
    line = next(line for line in row.splitlines() if line.startswith(name))
    assert line[len(name) :].startswith("  mechanism_supported")


def test_system_packages_go_under_the_unchanged_guest_build(
    recipe: Recipe, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def run(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(subprocess, "run", run)
    containerfile = REPO / "images" / "guest" / "Containerfile"
    build_image(recipe, containerfile)
    build_image(dataclasses.replace(recipe, system=True), containerfile)
    plain, system, guest = calls
    assert f"--build-arg=BASE_IMAGE={recipe.base_image}" in plain
    assert f"--file={containerfile.with_name('System.Containerfile')}" in system
    assert containerfile.with_name("System.Containerfile").is_file()
    assert f"--build-arg=BASE_IMAGE={recipe.base_image}" in system
    assert "--build-arg=SYSTEM_LOCK=system.lock" in system
    assert f"--tag={recipe.tag}-system" in system
    base = f"--build-arg=BASE_IMAGE={recipe.base_image}"
    assert guest == [
        arg.replace(base, f"--build-arg=BASE_IMAGE={recipe.tag}-system") for arg in plain
    ]
