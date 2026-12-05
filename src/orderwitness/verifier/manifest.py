"""Signed verdicts: what the verifier observed, bound to the exact candidate it checked.

Anyone with the verifier's public key can check a verdict with ``check_verdict``;
producing one needs the private key, which only the verifier holds.
"""

from __future__ import annotations

import json
import re
from enum import StrEnum
from typing import Annotated, Literal, Self

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import AfterValidator, Field, ValidationError, model_validator

from orderwitness.models.base import StrictModel
from orderwitness.models.candidate import Candidate, Sha256Hex
from orderwitness.models.enums import Verdict
from orderwitness.probe.mechanism import EXPECTED, MechanismReport, mechanism_schedule
from orderwitness.probe.witness import TRIALS_PER_ARM
from orderwitness.verifier.signing import is_valid, key_id

_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
ISSUABLE = frozenset(
    {Verdict.MECHANISM_SUPPORTED, Verdict.ORDER_WITNESS_ONLY, Verdict.INCONCLUSIVE, Verdict.STALE}
)


def _check_timestamp(value: str) -> str:
    if not _TIMESTAMP.fullmatch(value):
        raise ValueError("must be a UTC timestamp like 2026-12-05T09:30:00Z")
    return value


Timestamp = Annotated[str, AfterValidator(_check_timestamp)]


class StaleReason(StrEnum):
    PROJECT_TREE_CHANGED = "project_tree_changed"
    """The project no longer matches the candidate's tree digest, so nothing ran."""
    PROJECT_TREE_CHANGED_DURING_VERIFICATION = "project_tree_changed_during_verification"
    """The project changed while the arms ran, so their outcomes are not evidence."""


class VerifierIdentity(StrictModel):
    """Which key signed, which software ran, and under which operating-system account.

    The account is recorded by numeric uid only: verdicts are meant to be
    published, and an account name can identify a person.
    """

    key_id: Sha256Hex
    software: str = Field(min_length=1)
    os_uid: int = Field(ge=0)


class VerdictStatement(StrictModel):
    """The signed content of a verdict. Every field is covered by the signature."""

    schema_version: Literal[1]
    candidate: Candidate
    candidate_digest: Sha256Hex
    verdict: Verdict
    stale_reasons: tuple[StaleReason, ...] = ()
    project_tree_before: Sha256Hex
    project_tree_after: Sha256Hex | None = None
    report: MechanismReport | None = None
    verifier: VerifierIdentity
    issued_at: Timestamp

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.candidate_digest != self.candidate.digest():
            raise ValueError("candidate_digest does not match the candidate")
        if self.verdict not in ISSUABLE:
            raise ValueError(f"the verifier does not issue {self.verdict.value!r}")
        if self.verdict is Verdict.STALE:
            if not self.stale_reasons:
                raise ValueError("a stale verdict needs at least one reason")
            return self
        if self.stale_reasons:
            raise ValueError("only a stale verdict has stale reasons")
        self._check_evidence()
        return self

    def _check_evidence(self) -> None:
        tree = self.candidate.project_tree
        if not (self.project_tree_before == self.project_tree_after == tree):
            raise ValueError("a non-stale verdict needs the candidate's tree before and after")
        report = self.report
        if report is None:
            raise ValueError("a non-stale verdict needs the verifier's trial report")
        claim = (
            self.candidate.polluter,
            self.candidate.incident.victim,
            self.candidate.incident.signature,
            self.candidate.handle,
        )
        if (report.polluter, report.victim, report.target, report.handle) != claim:
            raise ValueError("the report is about a different claim than the candidate")
        if report.trials_per_arm != TRIALS_PER_ARM:
            raise ValueError(f"the verifier runs exactly {TRIALS_PER_ARM} trials per arm")
        if sorted(t.index for t in report.trials) != list(range(len(EXPECTED) * TRIALS_PER_ARM)):
            raise ValueError("the report must hold every scheduled trial exactly once")
        ran = tuple(t.recipe for t in sorted(report.trials, key=lambda t: t.index))
        if ran != mechanism_schedule(report.seed, report.trials_per_arm):
            raise ValueError("the trials did not run in the schedule their seed determines")
        if any(t.image != self.candidate.image for t in report.trials):
            raise ValueError("every trial must run in the candidate's image")
        if report.verdict is not self.verdict:
            raise ValueError("the verdict does not follow from the trial report")


class SignedVerdict(StrictModel):
    statement: VerdictStatement
    signature: str = Field(min_length=1)


class VerdictRejectedError(Exception):
    """The verdict is not authentic, or is not about the expected candidate."""


def check_verdict(
    text: str, public_key: Ed25519PublicKey, *, candidate: Candidate | None = None
) -> SignedVerdict:
    """Parse a signed verdict and prove it came, unmodified, from the holder of ``public_key``."""
    try:
        raw = json.loads(text)
        statement = raw["statement"]
    except (ValueError, TypeError, KeyError) as error:
        raise VerdictRejectedError("not a signed verdict document") from error
    try:
        signed = SignedVerdict.model_validate_json(text)
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise VerdictRejectedError(f"malformed verdict: {where}: {first['msg']}") from error
    if signed.statement.verifier.key_id != key_id(public_key):
        raise VerdictRejectedError("signed by a different verifier key")
    if not is_valid(public_key, statement, signed.signature):
        raise VerdictRejectedError("the signature does not match the verdict's content")
    if candidate is not None and signed.statement.candidate_digest != candidate.digest():
        raise VerdictRejectedError("the verdict is about a different candidate")
    return signed
