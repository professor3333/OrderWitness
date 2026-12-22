"""The check a signed bundle would post, and the digest an approval binds to (ADR 0035).

A check is rendered from the bundle's signed verdict and nothing else, so the
same bundle always gives the same check and the same digest. It carries the
short verdict and references to the evidence: node IDs, the handle, each arm's
counts and digests. Bundles hold no source text, messages or values, so a check
cannot either.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Literal

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import Field

from orderwitness.bundle.manifest import (
    CANDIDATE_FILE,
    MANIFEST_FILE,
    VERDICT_FILE,
    Bundle,
    load_bundle,
)
from orderwitness.bundle.report import arm_counts, meaning
from orderwitness.intake.github import MAX_SUMMARY_CHARS
from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Verdict
from orderwitness.models.incident import GitSha

MAX_TITLE_CHARS = 200
_GITHUB_REPOSITORY = re.compile(
    r"https://github\.com/([A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}?)(?:\.git)?/?"
)
_TITLES = {
    Verdict.MECHANISM_SUPPORTED: "Mechanism supported: {handle}",
    Verdict.ORDER_WITNESS_ONLY: "Order witness only: {handle} does not explain the failure",
    Verdict.INCONCLUSIVE: "Inconclusive: no order witness was established",
}


class CheckError(Exception):
    """This bundle cannot be published as a check."""


class CheckReport(StrictModel):
    """Exactly what would be posted, apart from the fixed status and neutral conclusion."""

    repository: str = Field(pattern=r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$")
    """The repository's full name on GitHub, ``owner/name``."""
    sha: GitSha
    name: Literal["OrderWitness"] = "OrderWitness"
    title: str = Field(min_length=1, max_length=MAX_TITLE_CHARS)
    summary: str = Field(min_length=1, max_length=MAX_SUMMARY_CHARS)

    def digest(self) -> str:
        """SHA-256 of the canonical JSON form: what an approval binds to."""
        canonical = json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True
        )
        return hashlib.sha256(canonical.encode()).hexdigest()


def load_check(bundle_dir: Path, trusted_key: Ed25519PublicKey) -> tuple[Bundle, CheckReport]:
    """Load a bundle signed by the trusted verifier key and render its check."""
    bundle = load_bundle(bundle_dir / MANIFEST_FILE, trusted_key=trusted_key)
    return bundle, render_check(bundle)


def github_repository(url: str) -> str:
    """``owner/name`` for a github.com repository URL; anything else cannot carry a check."""
    match = _GITHUB_REPOSITORY.fullmatch(url)
    if match is None:
        raise CheckError(f"{url} is not a repository on github.com, so it cannot carry a check")
    return match.group(1)


def render_check(bundle: Bundle) -> CheckReport:
    statement = bundle.signed.statement
    if statement.verdict not in _TITLES:
        raise CheckError(
            f"a {statement.verdict.value} verdict reports on no trial, so it is not published"
        )
    candidate = statement.candidate
    incident = candidate.incident
    target = incident.signature
    handle = f"`{candidate.handle}`"
    verdict_sha256 = next(f.sha256 for f in bundle.manifest.files if f.path == VERDICT_FILE)
    lines = [
        "**Advisory.** This check never passes or fails a commit; CI does that. OrderWitness's "
        "independent verifier signed this finding, and the project's owner approved posting it.",
        "",
        "| | |",
        "|:--|:--|",
        f"| Verdict | {statement.verdict.value.replace('_', ' ')} |",
        f"| Polluter | `{candidate.polluter}` |",
        f"| Victim | `{incident.victim}` |",
        f"| State handle | {handle} |",
        f"| Target failure | {target.phase.value} phase · `{target.exception_type}` · "
        f"`{target.location}` |",
        "",
        meaning(statement.verdict, candidate.handle),
        "",
    ]
    if statement.report is not None:
        lines += [
            f"Five arms, {statement.report.trials_per_arm} fresh trials each, in a schedule the "
            f"verifier chose (seed {statement.report.seed}):",
            "",
            "| Arm | Expected | Observed |",
            "|:--|:--|:--|",
        ]
        for recipe, expected, matching, total, others in arm_counts(statement.report):
            detail = f" (other: {', '.join(others)})" if others else ""
            lines.append(f"| {recipe.value} | `{expected.value}` | {matching}/{total}{detail} |")
        lines.append("")
    name = bundle.manifest.name
    lines += [
        f"**Evidence.** Bundle `{name}`: manifest SHA-256 `{bundle.manifest_sha256}`, verdict "
        f"SHA-256 `{verdict_sha256}`, signed by verifier key `{statement.verifier.key_id}`.",
        "",
        "```bash",
        f"ow check --verdict {name}/{VERDICT_FILE} --candidate {name}/{CANDIDATE_FILE} "
        "--public-key verifier.pub",
    ]
    if statement.report is not None:
        lines.append(
            f"ow replay {name}/{MANIFEST_FILE} --project PATH/TO/PROJECT --public-key verifier.pub"
        )
    lines.append("```")
    title = _TITLES[statement.verdict].format(handle=candidate.handle)
    if len(title) > MAX_TITLE_CHARS:
        title = title[: MAX_TITLE_CHARS - 1] + "…"
    return CheckReport(
        repository=github_repository(incident.repository),
        sha=incident.revision,
        title=title,
        summary="\n".join(lines) + "\n",
    )
