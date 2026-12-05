import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from orderwitness.bundle.manifest import (
    BundleError,
    export_bundle,
    load_bundle,
)
from orderwitness.models import Verdict
from tests.unit.verdicts import Keys, make_keys, signed_json, statement


def pem(public: Ed25519PublicKey) -> bytes:
    return public.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )


@pytest.fixture
def bundle_dir(keys: Keys, tmp_path: Path) -> Path:
    out = tmp_path / "parse_it-claim"
    export_bundle(signed_json(keys[0], statement(keys[1])), pem(keys[1]), out)
    return out


def rewrite_manifest(bundle_dir: Path, change: Callable[[dict[str, Any]], Any]) -> None:
    path = bundle_dir / "manifest.json"
    manifest = json.loads(path.read_text())
    change(manifest)
    path.write_text(json.dumps(manifest))


def refresh_digest(bundle_dir: Path, name: str) -> None:
    data = (bundle_dir / name).read_bytes()

    def update(manifest: dict[str, Any]) -> None:
        entry = next(f for f in manifest["files"] if f["path"] == name)
        entry["sha256"], entry["size"] = hashlib.sha256(data).hexdigest(), len(data)

    rewrite_manifest(bundle_dir, update)


def test_an_exported_bundle_loads_and_describes_its_verdict(bundle_dir: Path, keys: Keys) -> None:
    bundle = load_bundle(bundle_dir / "manifest.json", trusted_key=keys[1])
    assert bundle.manifest.verdict is Verdict.MECHANISM_SUPPORTED
    assert bundle.manifest.replay is not None
    assert sorted(p.name for p in bundle_dir.iterdir()) == [
        "candidate.json",
        "manifest.json",
        "report.md",
        "verdict.json",
        "verifier.pub",
    ]
    assert "ow replay parse_it-claim/manifest.json" in (bundle_dir / "report.md").read_text()


def test_a_renamed_bundle_directory_still_loads(bundle_dir: Path) -> None:
    moved = bundle_dir.rename(bundle_dir.with_name("somewhere-else"))
    assert load_bundle(moved / "manifest.json").manifest.name == "parse_it-claim"


def test_reviews_and_dotfiles_are_allowed_alongside(bundle_dir: Path) -> None:
    (bundle_dir / "reviews.jsonl").write_text("")
    (bundle_dir / ".DS_Store").write_bytes(b"\0")
    load_bundle(bundle_dir / "manifest.json")


@pytest.mark.parametrize("name", ["verdict.json", "candidate.json", "report.md", "verifier.pub"])
def test_editing_any_file_breaks_its_digest(bundle_dir: Path, name: str) -> None:
    path = bundle_dir / name
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(BundleError, match=re.escape(f"{name} does not match the digest")):
        load_bundle(bundle_dir / "manifest.json")


def test_an_edited_verdict_with_a_fixed_digest_fails_its_signature(bundle_dir: Path) -> None:
    path = bundle_dir / "verdict.json"
    document = json.loads(path.read_text())
    document["statement"]["issued_at"] = "2027-01-01T00:00:00Z"
    path.write_text(json.dumps(document))
    refresh_digest(bundle_dir, "verdict.json")
    with pytest.raises(BundleError, match="verdict rejected"):
        load_bundle(bundle_dir / "manifest.json")


def test_an_edited_report_with_a_fixed_digest_is_caught(bundle_dir: Path) -> None:
    path = bundle_dir / "report.md"
    path.write_text(path.read_text().replace("mechanism supported", "proven beyond doubt"))
    refresh_digest(bundle_dir, "report.md")
    with pytest.raises(BundleError, match=re.escape("report.md does not match the signed verdict")):
        load_bundle(bundle_dir / "manifest.json")


def test_an_edited_recipe_or_summary_is_caught(bundle_dir: Path) -> None:
    rewrite_manifest(bundle_dir, lambda m: m["replay"].update(seed=1))
    with pytest.raises(BundleError, match="replay recipe does not match"):
        load_bundle(bundle_dir / "manifest.json")
    rewrite_manifest(bundle_dir, lambda m: m.update(verdict="inconclusive"))
    with pytest.raises(BundleError, match="summary does not match"):
        load_bundle(bundle_dir / "manifest.json")


def test_a_bundle_signed_by_another_key_is_refused_when_a_key_is_pinned(
    bundle_dir: Path, tmp_path: Path
) -> None:
    _, other = make_keys(tmp_path / "other")
    with pytest.raises(BundleError, match="different key than the one you trust"):
        load_bundle(bundle_dir / "manifest.json", trusted_key=other)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda m: m.update(schema_version=2), "schema version 2 is not supported"),
        (lambda m: m.pop("format"), "not an OrderWitness bundle"),
        (lambda m: m.update(files=m["files"][:3]), "files must list exactly"),
    ],
)
def test_unsupported_or_incomplete_manifests_fail_clearly(
    bundle_dir: Path,
    change: Callable[[dict[str, Any]], Any],
    message: str,
) -> None:
    rewrite_manifest(bundle_dir, change)
    with pytest.raises(BundleError, match=message):
        load_bundle(bundle_dir / "manifest.json")


def test_unexpected_files_and_symlinks_are_refused(bundle_dir: Path, tmp_path: Path) -> None:
    (bundle_dir / "extra.py").write_text("print('hi')\n")
    with pytest.raises(BundleError, match=re.escape("unexpected files in the bundle: extra.py")):
        load_bundle(bundle_dir / "manifest.json")
    (bundle_dir / "extra.py").unlink()
    outside = tmp_path / "outside.md"
    outside.write_bytes((bundle_dir / "report.md").read_bytes())
    (bundle_dir / "report.md").unlink()
    (bundle_dir / "report.md").symlink_to(outside)
    with pytest.raises(BundleError, match="must be a regular file"):
        load_bundle(bundle_dir / "manifest.json")


def test_export_refuses_forged_verdicts_and_occupied_directories(
    keys: Keys, tmp_path: Path
) -> None:
    forger_private, _ = make_keys(tmp_path / "forger")
    forged = signed_json(forger_private, statement(keys[1]))
    with pytest.raises(BundleError, match="verdict rejected"):
        export_bundle(forged, pem(keys[1]), tmp_path / "forged")
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "keep.txt").write_text("mine")
    with pytest.raises(BundleError, match="not an empty directory"):
        export_bundle(signed_json(keys[0], statement(keys[1])), pem(keys[1]), occupied)
    assert (occupied / "keep.txt").read_text() == "mine"
