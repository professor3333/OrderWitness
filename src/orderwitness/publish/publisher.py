"""Approving a check and publishing it once (ADRs 0035 and 0043).

The owner approves the exact check a bundle renders to, by its digest. Publishing
renders it again, needs that approval in force and the owner's acceptance of the
bundle, and records the publication in the ledger before GitHub is asked. If an
earlier attempt may have reached GitHub, the commit's check runs are searched
for the digest before anything is posted again. A check is posted only while its
commit is still on a branch it was tested on, so a force-push that drops the
commit stops it.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import NamedTuple

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from orderwitness.bundle.manifest import Bundle
from orderwitness.bundle.review import Decision, disposition, read_reviews
from orderwitness.intake.github import GitHubApp, Scope, check_branch_name
from orderwitness.intake.webhook import Allowlist, Installation
from orderwitness.ledger.records import Approval, IntakeCode, Publication, PublicationState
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


class Published(NamedTuple):
    publication: Publication
    check: CheckReport
    outcome: Outcome
    place: str | None
    """Where the commit was found just before posting, or None if nothing was posted now."""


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
    branch: str | None = None,
) -> Published:
    """Post the bundle's check once, as approved, while its commit is on a tested branch.

    ``branch`` names the branch the commit was tested on, for a finding no recorded
    delivery names; otherwise the recorded runs name it (ADR 0043).
    """
    bundle, check = load_check(bundle_dir, trusted_key)
    digest = check.digest()
    earlier = ledger.publication(digest)
    if earlier is not None and earlier.state is PublicationState.PUBLISHED:
        return Published(earlier, check, Outcome.ALREADY, None)
    _accepted(bundle)
    installation = _installation(allowlist, check.repository)
    if ledger.approval_in_force(digest) is None:
        raise PublishError(
            f"no approval of check {digest[:12]} is in force; run ow approve-check first"
        )
    token: str | None = None
    if earlier is not None:
        token = app.installation_token(
            installation.id, installation.repository_id, Scope.CHECKS_WRITE
        )
        for run in app.check_runs(token, installation.repository, check.sha):
            if run.external_id == digest:
                found = ledger.record_published(digest, check_run_id=run.id, html_url=run.html_url)
                return Published(found, check, Outcome.FOUND, None)
    branches = tested_branches(ledger, app, installation, check.sha, branch)
    place = still_on_a_branch(app, installation, check.sha, branches)
    dispatched = ledger.dispatch_publication(
        check_digest=digest,
        repository=check.repository,
        repository_id=installation.repository_id,
        sha=check.sha,
    )
    if token is None:
        token = app.installation_token(
            installation.id, installation.repository_id, Scope.CHECKS_WRITE
        )
    made = app.create_check_run(
        token,
        installation.repository,
        sha=dispatched.sha,
        external_id=digest,
        title=check.title,
        summary=check.summary,
    )
    posted = ledger.record_published(digest, check_run_id=made.id, html_url=made.html_url)
    return Published(posted, check, Outcome.POSTED, place)


def tested_branches(
    ledger: Ledger, app: GitHubApp, installation: Installation, sha: str, named: str | None
) -> tuple[str, ...]:
    """The branches the commit was tested on: its recorded runs', or the one named.

    Each recorded delivery for the commit names a workflow run; GitHub is asked for the
    run's branch now, with an ``actions: read`` token. Without a recorded delivery, the
    owner must name the branch.
    """
    runs = sorted(
        {
            delivery.workflow_run_id
            for delivery in ledger.deliveries()
            if delivery.code is IntakeCode.RECORDED
            and delivery.repository_id == installation.repository_id
            and delivery.sha == sha
            and delivery.workflow_run_id is not None
        }
    )
    if not runs:
        if named is None:
            raise PublishError(
                f"no recorded delivery names commit {sha[:12]}, so the branch it was tested on "
                "is not known; name it with --branch"
            )
        return (_branch(named),)
    if named is not None:
        raise PublishError(
            f"the recorded runs of commit {sha[:12]} name the branches it was tested on; "
            "leave out --branch"
        )
    token = app.installation_token(installation.id, installation.repository_id, Scope.ACTIONS_READ)
    branches: list[str] = []
    for run_id in runs:
        run = app.workflow_run(token, installation.repository, run_id)
        if run.head_sha != sha or run.repository.id != installation.repository_id:
            raise PublishError(
                f"workflow run {run_id} no longer names commit {sha[:12]} of "
                f"{installation.repository}"
            )
        if run.head_branch is not None and run.head_branch not in branches:
            branches.append(_branch(run.head_branch))
    if not branches:
        raise PublishError(f"no recorded run of commit {sha[:12]} names a branch")
    return tuple(branches)


def still_on_a_branch(
    app: GitHubApp, installation: Installation, sha: str, branches: tuple[str, ...]
) -> str:
    """Where the commit is now, among its tested branches, or PublishError (ADR 0043).

    A branch that is gone counts through the default branch, so a branch deleted after
    merging still counts.
    """
    token = app.installation_token(installation.id, installation.repository_id, Scope.CONTENTS_READ)
    repository = installation.repository
    left: list[str] = []
    default: tuple[str, bool] | None = None
    for branch in branches:
        comparison = app.compare(token, repository, branch, sha)
        if comparison is not None:
            if comparison.on_branch:
                return f"on branch {branch}"
            left.append(
                f"no longer on branch {branch} (GitHub compares it as {comparison.status}, "
                f"{comparison.ahead_by} ahead)"
            )
            continue
        if default is None:
            try:
                name = app.default_branch(token, repository)
            except ValueError as error:
                raise PublishError(str(error)) from error
            on_default = app.compare(token, repository, name, sha)
            default = (name, on_default is not None and on_default.on_branch)
        name, on_default_branch = default
        if on_default_branch:
            return f"on {name}, the default branch; branch {branch} is gone"
        left.append(f"not on {name}, the default branch, and branch {branch} is gone")
    raise PublishError(
        f"commit {sha[:12]} is {'; '.join(left)}. A check is posted only while its commit is "
        "on a branch it was tested on (ADR 0043)"
    )


def _branch(name: str) -> str:
    try:
        return check_branch_name(name)
    except ValueError as error:
        raise PublishError(str(error)) from error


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
