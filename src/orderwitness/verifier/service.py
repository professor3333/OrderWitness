"""Verify a frozen candidate: re-check its inputs, run every arm in fresh guests, sign the verdict.

Only the verifier program may import this module, because it signs with the
private key. The controller never chooses the schedule: the verifier draws its
own seed and records it, so anyone can replay the same schedule later.
"""

from __future__ import annotations

import os
import secrets
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from orderwitness import __version__
from orderwitness.models.candidate import Candidate
from orderwitness.models.enums import Verdict
from orderwitness.models.incident import Workspace
from orderwitness.probe.mechanism import MechanismReport, MechanismRunner, verify_mechanism
from orderwitness.sandbox.container import ContainerRunner
from orderwitness.telemetry.spans import span
from orderwitness.tree import tree_digest
from orderwitness.verifier.manifest import (
    SignedVerdict,
    StaleReason,
    VerdictStatement,
    VerifierIdentity,
)
from orderwitness.verifier.signing import key_id, sign

RunnerFactory = Callable[[Candidate], MechanismRunner]


def container_runner(candidate: Candidate) -> ContainerRunner:
    """A runner pinned to the candidate's content-addressed image, configured from its incident."""
    config = candidate.incident.runner
    return ContainerRunner(
        image=candidate.image,
        hash_seed=config.hash_seed or "0",
        disabled_plugins=config.disabled_plugins,
        project_environment=config.environment,
        scratch_copy=config.workspace is Workspace.SCRATCH_COPY,
    )


def verify_candidate(
    candidate: Candidate,
    project: Path,
    private_key: Ed25519PrivateKey,
    *,
    runner_factory: RunnerFactory = container_runner,
    seed: int | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> SignedVerdict:
    """Return a signed verdict. A project that no longer matches the candidate is stale."""
    with span("ow.verify", {"ow.candidate_digest": candidate.digest()}) as traced:
        signed = _verify(candidate, project, private_key, runner_factory, seed, now)
        statement = signed.statement
        traced.set_attribute("ow.verdict", statement.verdict.value)
        traced.set_attribute("ow.stale_reasons", len(statement.stale_reasons))
        traced.set_attribute("ow.verifier_key_id", statement.verifier.key_id)
        return signed


def _verify(
    candidate: Candidate,
    project: Path,
    private_key: Ed25519PrivateKey,
    runner_factory: RunnerFactory,
    seed: int | None,
    now: Callable[[], datetime],
) -> SignedVerdict:
    before = tree_digest(project).sha256
    after: str | None = None
    report: MechanismReport | None = None
    reasons: tuple[StaleReason, ...] = ()
    if before != candidate.project_tree:
        verdict = Verdict.STALE
        reasons = (StaleReason.PROJECT_TREE_CHANGED,)
    else:
        report = verify_mechanism(
            runner_factory(candidate),
            project,
            candidate.polluter,
            candidate.incident.victim,
            candidate.incident.signature,
            candidate.handle,
            seed=secrets.randbelow(2**31) if seed is None else seed,
        )
        after = tree_digest(project).sha256
        if after != before:
            verdict = Verdict.STALE
            reasons = (StaleReason.PROJECT_TREE_CHANGED_DURING_VERIFICATION,)
        else:
            verdict = report.verdict
    statement = VerdictStatement(
        schema_version=1,
        candidate=candidate,
        candidate_digest=candidate.digest(),
        verdict=verdict,
        stale_reasons=reasons,
        project_tree_before=before,
        project_tree_after=after,
        report=report,
        verifier=identity(private_key),
        issued_at=now().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    return SignedVerdict(
        statement=statement, signature=sign(private_key, statement.model_dump(mode="json"))
    )


def identity(private_key: Ed25519PrivateKey) -> VerifierIdentity:
    return VerifierIdentity(
        key_id=key_id(private_key.public_key()),
        software=f"orderwitness {__version__}",
        os_uid=os.getuid(),
    )
