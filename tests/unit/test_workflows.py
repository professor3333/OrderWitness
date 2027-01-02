"""Every workflow pins its actions, starts read-only and reads no secret."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from orderwitness.bundle.manifest import load_bundle
from orderwitness.reproduce import load_recipes
from orderwitness.verifier.signing import load_public_key

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((REPO / ".github" / "workflows").glob("*.yml"))


def test_the_workflows_are_found() -> None:
    assert {path.name for path in WORKFLOWS} >= {"ci.yml", "release.yml", "reproduce.yml"}


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_every_action_is_pinned_to_a_commit_with_its_tag_beside_it(path: Path) -> None:
    uses = re.findall(r"^\s*(?:-\s+)?uses:\s*(.+)$", path.read_text(), re.MULTILINE)
    assert uses
    for line in uses:
        assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+(\.\d+)*", line.strip()), line


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_every_workflow_starts_with_read_only_contents(path: Path) -> None:
    assert "\npermissions:\n  contents: read\n" in path.read_text()


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_no_workflow_reads_a_secret_or_runs_on_pull_request_target(path: Path) -> None:
    text = path.read_text()
    assert not re.search(r"\$\{\{\s*secrets\.", text)
    assert "pull_request_target" not in text


def test_a_ci_run_on_main_is_never_cancelled_by_the_next_merge() -> None:
    """A cancelled run marks a commit that passed with a red cross on every page that lists it.

    Within one concurrency group GitHub cancels a waiting run when a newer one queues, even when
    cancel-in-progress is off, so each commit on main needs a group of its own.
    """
    text = (REPO / ".github" / "workflows" / "ci.yml").read_text()
    assert "github.ref == 'refs/heads/main' && github.sha || github.ref" in text
    assert "cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}" in text


def test_the_hosted_reproduction_checks_the_boundary_in_images_it_builds() -> None:
    """ow doctor's canary runs only in images make reproduce has just built (ADR 0048)."""
    text = (REPO / ".github" / "workflows" / "reproduce.yml").read_text()
    named = re.findall(r"--image (\S+)", text)
    assert named
    assert "--json reproduce/doctor.json" in text
    assert "reproduce/doctor.json\n" in text.split("upload-artifact", 1)[1]
    public = load_public_key((REPO / "results" / "signed" / "verifier.pub").read_bytes())
    recipes = load_recipes(REPO / "recipes")
    built = set()
    for manifest in (REPO / "results" / "bundles").glob("*/manifest.json"):
        bundle = load_bundle(manifest, trusted_key=public)
        repository = bundle.signed.statement.candidate.incident.repository.rstrip("/")
        built.add(recipes[repository].tag)
    assert set(named) <= built


def test_the_vm_workflow_shows_a_refusal_before_it_installs_what_makes_the_vm_work() -> None:
    """Without the refusal, a seal that accepts every host would pass the rest (ADR 0056)."""
    text = (REPO / ".github" / "workflows" / "vm.yml").read_text()
    steps = re.findall(r"^      - name: (.+)$", text, re.MULTILINE)
    refusal = steps.index("Refuse a host that does not keep its shares read-only")
    assert refusal < steps.index("Install a pinned virtiofsd")
    assert refusal < steps.index("Run the container tests in the VM")
    assert "shares is writable, not read-only" in text
