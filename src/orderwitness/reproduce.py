"""Reproduce the published evidence on a clean machine.

For every recipe that a published bundle needs, this fetches the upstream
archive, checks its SHA-256, extracts it safely and checks the tree digest;
builds the guest image from the recipe; then replays every bundle with the
published verifier key pinned and reports whether each signed verdict was
reproduced. It needs network access for the archives and the image builds;
the replays themselves run offline in containers.

    uv run python -m orderwitness.reproduce        # or: make reproduce
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from orderwitness import __version__
from orderwitness.bundle.manifest import MANIFEST_FILE, BundleError, load_bundle
from orderwitness.bundle.replay import ReplayStatus, replay_bundle, replay_runner
from orderwitness.curation.system_lock import LOCK_NAME
from orderwitness.sandbox import ContainerRunnerError, engine_version
from orderwitness.tree import tree_digest
from orderwitness.verifier.signing import load_public_key

ARCHIVE_TIMEOUT_S = 300
BUILD_TIMEOUT_S = 3600


class ReproduceError(Exception):
    """A source, image or bundle could not be prepared; nothing was replayed for it."""


@dataclass(frozen=True)
class Recipe:
    name: str
    directory: Path
    repository: str
    revision: str
    archive_url: str
    archive_sha256: str
    tree_sha256: str
    tree_files: int
    base_image: str
    tag: str
    platform: str | None
    system: bool = False
    """Whether the recipe adds Debian packages under its Python environment (ADR 0055)."""

    @classmethod
    def load(cls, directory: Path) -> Recipe:
        source = json.loads((directory / "source.json").read_text())
        image = source["image"]
        return cls(
            name=directory.name,
            directory=directory,
            repository=source["repository"].rstrip("/"),
            revision=source["revision"],
            archive_url=source["archive"]["url"],
            archive_sha256=source["archive"]["sha256"],
            tree_sha256=source["tree"]["sha256"],
            tree_files=source["tree"]["files"],
            base_image=image["base"],
            tag=image["tag"],
            platform=image.get("platform"),
            system="system" in image,
        )


def load_recipes(root: Path) -> dict[str, Recipe]:
    """Every recipe under ``root``, keyed by repository URL."""
    recipes = [Recipe.load(d) for d in sorted(root.iterdir()) if (d / "source.json").is_file()]
    return {recipe.repository: recipe for recipe in recipes}


def fetch_source(recipe: Recipe, workspaces: Path) -> Path:
    """Download, verify and extract the recipe's source; reuse a verified earlier extraction."""
    project = workspaces / recipe.name
    if project.is_dir():
        _check_tree(recipe, project)
        return project
    archives = workspaces / "archives"
    archives.mkdir(parents=True, exist_ok=True)
    archive = archives / f"{recipe.name}-{recipe.revision}.tar.gz"
    if not archive.is_file():
        _download(recipe.archive_url, archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != recipe.archive_sha256:
        archive.unlink()
        raise ReproduceError(f"{recipe.name}: archive SHA-256 {digest} is not the recorded one")
    staging = workspaces / f".{recipe.name}.partial"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    _extract_stripped(archive, staging)
    _check_tree(recipe, staging)
    staging.rename(project)
    return project


def _download(url: str, destination: Path, attempts: int = 3) -> None:
    if not url.startswith(("https://", "file://")):
        raise ReproduceError(f"refusing to download from {url!r}")
    partial = destination.with_suffix(".partial")
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=ARCHIVE_TIMEOUT_S) as response:  # noqa: S310
                partial.write_bytes(response.read())
            partial.rename(destination)
            return
        except OSError as error:
            if attempt == attempts:
                raise ReproduceError(f"cannot download {url}: {error}") from error
            time.sleep(5 * attempt)


def _extract_stripped(archive: Path, destination: Path) -> None:
    """Extract without the archive's top-level directory, refusing anything that escapes."""
    with tarfile.open(archive, "r:gz") as tar:
        members = []
        for member in tar.getmembers():
            parts = Path(member.name).parts
            if len(parts) < 2:
                continue
            member.name = str(Path(*parts[1:]))
            members.append(member)
        try:
            tar.extractall(destination, members=members, filter="data")
        except tarfile.FilterError as error:
            raise ReproduceError(f"{archive.name}: unsafe archive member: {error}") from error


def _check_tree(recipe: Recipe, project: Path) -> None:
    digest = tree_digest(project)
    if (digest.sha256, digest.files) != (recipe.tree_sha256, recipe.tree_files):
        raise ReproduceError(
            f"{recipe.name}: tree digest {digest.sha256[:16]} ({digest.files} files) is not the "
            f"recorded {recipe.tree_sha256[:16]} ({recipe.tree_files} files)"
        )


def build_image(recipe: Recipe, containerfile: Path, docker: str = "docker") -> None:
    """Build the recipe's image; its system packages, if any, go in a layer under it."""
    base = recipe.base_image
    if recipe.system:
        system = f"{recipe.tag}-system"
        layer = containerfile.with_name("System.Containerfile")
        _build(recipe, docker, layer, base, f"SYSTEM_LOCK={LOCK_NAME}", system)
        base = system
    _build(recipe, docker, containerfile, base, "LOCK=requirements.txt", recipe.tag)


def _build(
    recipe: Recipe, docker: str, containerfile: Path, base: str, lock: str, tag: str
) -> None:
    argv = [docker, "build", "--quiet"]
    if recipe.platform:
        argv.append(f"--platform={recipe.platform}")
    argv += [
        f"--file={containerfile}",
        f"--build-arg=BASE_IMAGE={base}",
        f"--build-arg={lock}",
        f"--tag={tag}",
        str(recipe.directory),
    ]
    result = subprocess.run(  # noqa: S603 - fixed engine arguments
        argv, capture_output=True, text=True, timeout=BUILD_TIMEOUT_S, check=False
    )
    if result.returncode != 0:
        tail = " | ".join(result.stderr.strip().splitlines()[-3:])
        raise ReproduceError(f"{recipe.name}: image build failed: {tail}")


@dataclass(frozen=True)
class Outcome:
    bundle: str
    signed: str
    replayed: str | None
    status: str
    same_image: bool | None
    detail: str = ""


def reproduce(
    repo: Path,
    *,
    workspaces: Path,
    out: Path,
    build: Callable[[Recipe], None] | None = None,
    log: Callable[[str], None] = print,
) -> list[Outcome]:
    """Prepare every recipe the bundles need, replay every bundle, and write a summary."""
    public = load_public_key((repo / "results" / "signed" / "verifier.pub").read_bytes())
    recipes = load_recipes(repo / "recipes")
    build = build or (lambda r: build_image(r, repo / "images" / "guest" / "Containerfile"))
    out.mkdir(parents=True, exist_ok=True)
    prepared: dict[str, Path | str] = {}
    outcomes = []
    for bundle_dir in sorted(p for p in (repo / "results" / "bundles").iterdir() if p.is_dir()):
        try:
            bundle = load_bundle(bundle_dir / MANIFEST_FILE, trusted_key=public)
        except BundleError as error:
            outcomes.append(
                Outcome(bundle_dir.name, "?", None, "bundle_rejected", None, str(error))
            )
            continue
        statement = bundle.signed.statement
        repository = statement.candidate.incident.repository.rstrip("/")
        recipe = recipes.get(repository)
        if recipe is None or bundle.manifest.replay is None:
            detail = "no recipe for this repository" if recipe is None else "nothing to replay"
            outcomes.append(
                Outcome(bundle_dir.name, statement.verdict.value, None, "skipped", None, detail)
            )
            continue
        if recipe.name not in prepared:
            log(f"preparing {recipe.name}: fetch, verify, build")
            try:
                project = fetch_source(recipe, workspaces)
                build(recipe)
                prepared[recipe.name] = project
            except (ReproduceError, subprocess.TimeoutExpired) as error:
                prepared[recipe.name] = str(error)
        project_or_error = prepared[recipe.name]
        if isinstance(project_or_error, str):
            outcomes.append(
                Outcome(
                    bundle_dir.name,
                    statement.verdict.value,
                    None,
                    "not_prepared",
                    None,
                    project_or_error,
                )
            )
            continue
        log(f"replaying {bundle_dir.name}")
        try:
            report = replay_bundle(
                bundle, project_or_error, replay_runner(bundle.manifest.replay, recipe.tag)
            )
        except ContainerRunnerError as error:
            outcomes.append(
                Outcome(
                    bundle_dir.name,
                    statement.verdict.value,
                    None,
                    "infrastructure",
                    None,
                    str(error),
                )
            )
            continue
        (out / f"{bundle_dir.name}.replay.json").write_text(report.model_dump_json(indent=2))
        outcomes.append(
            Outcome(
                bundle_dir.name,
                statement.verdict.value,
                report.replayed_verdict.value if report.replayed_verdict else None,
                report.status.value,
                report.same_image,
            )
        )
    (out / "summary.json").write_text(json.dumps(_summary(outcomes), indent=2) + "\n")
    return outcomes


def hosted_run(environ: Mapping[str, str]) -> dict[str, str] | None:
    """The GitHub Actions run, so a published summary can be traced back to it; None elsewhere."""
    if environ.get("GITHUB_ACTIONS") != "true":
        return None
    server = environ.get("GITHUB_SERVER_URL", "https://github.com")
    repository = environ.get("GITHUB_REPOSITORY", "")
    return {
        "provider": "github-actions",
        "image": f"{environ.get('ImageOS', 'unknown')} {environ.get('ImageVersion', 'unknown')}",
        "commit": environ.get("GITHUB_SHA", ""),
        "run": f"{server}/{repository}/actions/runs/{environ.get('GITHUB_RUN_ID', '')}",
    }


def _summary(outcomes: Sequence[Outcome]) -> dict[str, object]:
    summary: dict[str, object] = {
        "orderwitness": __version__,
        "machine": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "engine": engine_version(),
        },
        "reproduced": sum(o.status == ReplayStatus.REPRODUCED.value for o in outcomes),
        "bundles": [o.__dict__ for o in outcomes],
    }
    hosted = hosted_run(os.environ)
    if hosted is not None:
        summary["hosted_run"] = hosted
    return summary


def table(outcomes: Sequence[Outcome]) -> str:
    width = max([len("bundle"), *(len(o.bundle) for o in outcomes)]) + 2
    lines = [f"{'bundle':<{width}}{'signed':<22}{'replayed':<22}status"]
    for o in outcomes:
        note = " (rebuilt image)" if o.same_image is False else ""
        lines.append(f"{o.bundle:<{width}}{o.signed:<22}{o.replayed or '-':<22}{o.status}{note}")
        if o.detail:
            lines.append(f"    {o.detail}")
    reproduced = sum(o.status == ReplayStatus.REPRODUCED.value for o in outcomes)
    lines.append(f"reproduced {reproduced} of {len(outcomes)} bundles")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m orderwitness.reproduce", description=__doc__)
    parser.add_argument("--workspaces", type=Path, default=Path("workspaces"))
    parser.add_argument("--out", type=Path, default=Path("reproduce"))
    args = parser.parse_args(argv)
    if engine_version() is None:
        print("reproduce: no container engine answered; start Docker or OrbStack", file=sys.stderr)
        return 3
    outcomes = reproduce(Path.cwd(), workspaces=args.workspaces, out=args.out)
    print(table(outcomes))
    print(f"wrote {args.out / 'summary.json'}")
    return 0 if outcomes and all(o.status == "reproduced" for o in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
