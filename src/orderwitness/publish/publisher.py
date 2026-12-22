"""Approving a check and publishing it once (ADR 0035).

The owner approves the exact check a bundle renders to, by its digest. Publishing
renders it again, needs that approval in force and the owner's acceptance of the
bundle, and records the publication in the ledger before GitHub is asked. If an
earlier attempt may have reached GitHub, the commit's check runs are searched
for the digest before anything is posted again.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from orderwitness.bundle.manifest import Bundle
from orderwitness.bundle.review import Decision, disposition, read_reviews
from orderwitness.intake.github import GitHubApp, Scope
from orderwitness.intake.webhook import Allowlist, Installation
from orderwitness.ledger.records import Approval, Publication, PublicationState
from orderwitness.ledger.store import Ledger
from orderwitness.publish.check import CheckReport, load_check


class PublishError(Exception):
    """The check cannot be approved or published as things stand; nothing was sent."""


class Outcome(StrEnum):
    POSTED = "posted"
    """GitHub created the check now."""
    FOUND = "found"
    """An earlier attempt had created it; it is now recorded."""
    ALREADY = "already published"
    """The ledger had it as published; nothing was asked of GitHub."""


def approve(
    ledger: Ledger,
    bundle_dir: Path,
    trusted_key: Ed25519PublicKey,
    *,
    approver: str,
    lasts_ms: int,
) -> tuple[Approval, CheckReport]:
    """Record the owner's approval of the check the bundle renders to."""
    bundle, check = load_check(bundle_dir, trusted_key)
    _accepted(bundle)
    approval = ledger.approve_check(
        check_digest=check.digest(),
        repository=check.repository,
        sha=check.sha,
        approver=approver,
        lasts_ms=lasts_ms,
    )
    return approval, check


def publish(
    ledger: Ledger,
    bundle_dir: Path,
    trusted_key: Ed25519PublicKey,
    *,
    app: GitHubApp,
    allowlist: Allowlist,
) -> tuple[Publication, CheckReport, Outcome]:
    """Post the bundle's check once, as approved, and record it."""
    bundle, check = load_check(bundle_dir, trusted_key)
    digest = check.digest()
    earlier = ledger.publication(digest)
    if earlier is not None and earlier.state is PublicationState.PUBLISHED:
        return earlier, check, Outcome.ALREADY
    _accepted(bundle)
    installation = _installation(allowlist, check.repository)
    if ledger.approval_in_force(digest) is None:
        raise PublishError(
            f"no approval of check {digest[:12]} is in force; run ow approve-check first"
        )
    dispatched = ledger.dispatch_publication(
        check_digest=digest,
        repository=check.repository,
        repository_id=installation.repository_id,
        sha=check.sha,
    )
    token = app.installation_token(installation.id, installation.repository_id, Scope.CHECKS_WRITE)
    if earlier is not None:
        for run in app.check_runs(token, installation.repository, check.sha):
            if run.external_id == digest:
                found = ledger.record_published(digest, check_run_id=run.id, html_url=run.html_url)
                return found, check, Outcome.FOUND
    made = app.create_check_run(
        token,
        installation.repository,
        sha=dispatched.sha,
        external_id=digest,
        title=check.title,
        summary=check.summary,
    )
    posted = ledger.record_published(digest, check_run_id=made.id, html_url=made.html_url)
    return posted, check, Outcome.POSTED


def _accepted(bundle: Bundle) -> None:
    review = disposition(read_reviews(bundle))
    if review is None or review.decision is not Decision.ACCEPTED:
        decision = "no decision" if review is None else review.decision.value
        raise PublishError(
            f"the owner's decision on bundle {bundle.manifest.name} is {decision}; only an "
            "accepted finding is published (ow review BUNDLE --decision accepted)"
        )


def _installation(allowlist: Allowlist, repository: str) -> Installation:
    """The allowlisted installation for the repository; GitHub's names ignore case."""
    for installation in allowlist.installations:
        if installation.repository.casefold() == repository.casefold():
            return installation
    raise PublishError(f"{repository} is not on the allowlist, so no check is posted to it")
