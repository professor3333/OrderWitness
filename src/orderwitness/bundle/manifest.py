"""Export and load evidence bundles.

A bundle is a directory::

    manifest.json   format, schema version, file digests, the replay recipe
    verdict.json    the signed verdict, byte for byte as the verifier wrote it
    candidate.json  the frozen claim
    verifier.pub    the public key that checks the verdict
    report.md       the reviewer's report
    reviews.jsonl   owner decisions, appended later (not covered by the manifest)

The manifest is not signed. Loading proves every file against its digest,
checks the verdict's signature, and re-derives the recipe and the report from
the signed verdict, so trust rests on the signature alone.
"""

from __future__ import annotations

import hashlib
import json
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Final, Literal, Self

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import AfterValidator, Field, ValidationError, model_validator

from orderwitness import __version__
from orderwitness.bundle.recipe import ReplayRecipe, replay_recipe
from orderwitness.bundle.report import REPORT_FILE, render_report
from orderwitness.console import describe
from orderwitness.models.base import StrictModel
from orderwitness.models.candidate import Candidate, Sha256Hex
from orderwitness.models.enums import Verdict
from orderwitness.verifier.manifest import SignedVerdict, VerdictRejectedError, check_verdict
from orderwitness.verifier.signing import key_id, load_public_key

FORMAT: Final = "orderwitness-bundle"
SCHEMA_VERSION: Final = 1
MANIFEST_FILE: Final = "manifest.json"
VERDICT_FILE: Final = "verdict.json"
CANDIDATE_FILE: Final = "candidate.json"
PUBLIC_KEY_FILE: Final = "verifier.pub"
REVIEWS_FILE: Final = "reviews.jsonl"
EvidencePath = Literal["verdict.json", "candidate.json", "verifier.pub", "report.md"]
EVIDENCE_FILES: tuple[EvidencePath, ...] = (
    "verdict.json",
    "candidate.json",
    "verifier.pub",
    "report.md",
)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def _check_name(value: str) -> str:
    if not _NAME.fullmatch(value):
        raise ValueError(
            "must be letters, digits, '.', '_' or '-', starting with a letter or digit"
        )
    return value


BundleName = Annotated[str, AfterValidator(_check_name)]


class BundleError(Exception):
    """The bundle is unreadable, unsupported, incomplete, modified or not authentic."""


class BundleFile(StrictModel):
    path: EvidencePath
    sha256: Sha256Hex
    size: int = Field(ge=0)


class BundleManifest(StrictModel):
    format: Literal["orderwitness-bundle"]
    schema_version: Literal[1]
    name: BundleName
    created_by: str = Field(min_length=1)
    verdict: Verdict
    candidate_digest: Sha256Hex
    verifier_key_id: Sha256Hex
    files: tuple[BundleFile, ...]
    replay: ReplayRecipe | None

    @model_validator(mode="after")
    def _check_files(self) -> Self:
        if sorted(f.path for f in self.files) != sorted(EVIDENCE_FILES):
            raise ValueError(f"files must list exactly: {', '.join(EVIDENCE_FILES)}")
        return self


@dataclass(frozen=True)
class Bundle:
    directory: Path
    manifest: BundleManifest
    manifest_sha256: str
    signed: SignedVerdict
    public_key: Ed25519PublicKey


def export_bundle(verdict_text: str, public_key_pem: bytes, out: Path) -> Bundle:
    """Write a bundle for an authentic verdict into ``out``, which must not exist or be empty."""
    try:
        public = load_public_key(public_key_pem)
    except ValueError as error:
        raise BundleError("not an Ed25519 public key") from error
    try:
        signed = check_verdict(verdict_text, public)
    except VerdictRejectedError as error:
        raise BundleError(f"verdict rejected: {error}") from error
    try:
        name = _check_name(out.name)
    except ValueError as error:
        raise BundleError(f"bundle directory name {out.name!r} {error}") from error
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise BundleError(f"{out} already exists and is not an empty directory")
    out.mkdir(parents=True, exist_ok=True)
    contents: dict[EvidencePath, bytes] = {
        VERDICT_FILE: verdict_text.encode(),
        CANDIDATE_FILE: (signed.statement.candidate.model_dump_json(indent=2) + "\n").encode(),
        PUBLIC_KEY_FILE: public_key_pem,
        REPORT_FILE: render_report(signed, bundle_name=name).encode(),
    }
    for path, data in contents.items():
        (out / path).write_bytes(data)
    manifest = BundleManifest(
        format=FORMAT,
        schema_version=SCHEMA_VERSION,
        name=name,
        created_by=f"orderwitness {__version__}",
        verdict=signed.statement.verdict,
        candidate_digest=signed.statement.candidate_digest,
        verifier_key_id=key_id(public),
        files=tuple(
            BundleFile(path=path, sha256=_sha256(data), size=len(data))
            for path, data in contents.items()
        ),
        replay=replay_recipe(signed.statement),
    )
    (out / MANIFEST_FILE).write_text(manifest.model_dump_json(indent=2) + "\n")
    return load_bundle(out / MANIFEST_FILE)


def load_bundle(manifest_path: Path, *, trusted_key: Ed25519PublicKey | None = None) -> Bundle:
    """Load a bundle and prove every part of it against the signed verdict."""
    manifest_bytes = _read(manifest_path)
    manifest = _parse_manifest(manifest_bytes)
    directory = manifest_path.parent
    unexpected = sorted(
        entry.name
        for entry in directory.iterdir()
        if not entry.name.startswith(".")
        and entry.name not in {*EVIDENCE_FILES, MANIFEST_FILE, REVIEWS_FILE}
    )
    if unexpected:
        raise BundleError(f"unexpected files in the bundle: {', '.join(unexpected)}")
    data: dict[str, bytes] = {}
    for entry in manifest.files:
        content = _read(directory / entry.path)
        if len(content) != entry.size or _sha256(content) != entry.sha256:
            raise BundleError(f"{entry.path} does not match the digest in the manifest")
        data[entry.path] = content
    try:
        public = load_public_key(data[PUBLIC_KEY_FILE])
    except ValueError as error:
        raise BundleError(f"{PUBLIC_KEY_FILE} is not an Ed25519 public key") from error
    if trusted_key is not None and key_id(trusted_key) != key_id(public):
        raise BundleError("the bundle was signed with a different key than the one you trust")
    try:
        candidate = Candidate.model_validate_json(data[CANDIDATE_FILE])
        signed = check_verdict(data[VERDICT_FILE].decode(), public, candidate=candidate)
    except ValidationError as error:
        raise BundleError(f"invalid {CANDIDATE_FILE}:\n{describe(error)}") from error
    except VerdictRejectedError as error:
        raise BundleError(f"verdict rejected: {error}") from error
    statement = signed.statement
    if (manifest.verdict, manifest.candidate_digest, manifest.verifier_key_id) != (
        statement.verdict,
        statement.candidate_digest,
        key_id(public),
    ):
        raise BundleError("the manifest's summary does not match the signed verdict")
    if manifest.replay != replay_recipe(statement):
        raise BundleError("the manifest's replay recipe does not match the signed verdict")
    if data[REPORT_FILE].decode() != render_report(signed, bundle_name=manifest.name):
        raise BundleError(f"{REPORT_FILE} does not match the signed verdict")
    return Bundle(
        directory=directory,
        manifest=manifest,
        manifest_sha256=_sha256(manifest_bytes),
        signed=signed,
        public_key=public,
    )


def _parse_manifest(content: bytes) -> BundleManifest:
    try:
        raw = json.loads(content)
    except ValueError as error:
        raise BundleError("the manifest is not JSON") from error
    if not isinstance(raw, dict) or raw.get("format") != FORMAT:
        raise BundleError("not an OrderWitness bundle manifest")
    if raw.get("schema_version") != SCHEMA_VERSION:
        raise BundleError(
            f"bundle schema version {raw.get('schema_version')!r} is not supported: "
            f"orderwitness {__version__} reads version {SCHEMA_VERSION}"
        )
    try:
        return BundleManifest.model_validate_json(content)
    except ValidationError as error:
        raise BundleError(f"invalid manifest:\n{describe(error)}") from error


def _read(path: Path) -> bytes:
    """Read a regular file that is not a symlink."""
    try:
        mode = path.lstat().st_mode
        if not stat.S_ISREG(mode):
            raise BundleError(f"{path.name} must be a regular file, not a link or directory")
        return path.read_bytes()
    except OSError as error:
        raise BundleError(f"cannot read {path.name}: {error.strerror}") from error


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
