"""The owner's decision on a bundle, kept in an append-only log beside it.

Each entry is bound to the digest of the manifest it reviewed. Later entries
supersede earlier ones; nothing is ever rewritten.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal, Self

from pydantic import Field, ValidationError, model_validator

from orderwitness.bundle.manifest import REVIEWS_FILE, Bundle, BundleError
from orderwitness.models.base import StrictModel
from orderwitness.models.candidate import Sha256Hex
from orderwitness.verifier.manifest import Timestamp


class Decision(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    NEEDS_MORE_EVIDENCE = "needs_more_evidence"


class Review(StrictModel):
    schema_version: Literal[1]
    sequence: int = Field(ge=0)
    manifest_sha256: Sha256Hex
    candidate_digest: Sha256Hex
    decision: Decision
    reason: str = Field(default="", max_length=2000)
    reviewer: str | None = Field(default=None, min_length=1, max_length=200)
    recorded_at: Timestamp

    @model_validator(mode="after")
    def _check_reason(self) -> Self:
        if self.decision is Decision.REJECTED and not self.reason.strip():
            raise ValueError("a rejection needs a reason")
        if "\n" in self.reason or (self.reviewer and "\n" in self.reviewer):
            raise ValueError("reason and reviewer must be single lines")
        return self


def read_reviews(bundle: Bundle) -> tuple[Review, ...]:
    """Every review of this bundle, oldest first. Refuses a log that was edited or is foreign."""
    path = bundle.directory / REVIEWS_FILE
    if not path.exists():
        return ()
    reviews: list[Review] = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        try:
            review = Review.model_validate_json(line)
        except ValidationError as error:
            raise BundleError(f"{REVIEWS_FILE} line {number} is not a valid review") from error
        if review.sequence != len(reviews):
            raise BundleError(f"{REVIEWS_FILE} line {number} is out of sequence")
        if review.manifest_sha256 != bundle.manifest_sha256:
            raise BundleError(f"{REVIEWS_FILE} line {number} reviews a different bundle")
        reviews.append(review)
    return tuple(reviews)


def append_review(
    bundle: Bundle,
    decision: Decision,
    reason: str = "",
    reviewer: str | None = None,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> Review:
    """Append a decision. It supersedes earlier ones without changing them."""
    review = Review(
        schema_version=1,
        sequence=len(read_reviews(bundle)),
        manifest_sha256=bundle.manifest_sha256,
        candidate_digest=bundle.signed.statement.candidate_digest,
        decision=decision,
        reason=reason.strip(),
        reviewer=reviewer,
        recorded_at=now().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    descriptor = os.open(
        bundle.directory / REVIEWS_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644
    )
    with os.fdopen(descriptor, "a") as log:
        log.write(review.model_dump_json() + "\n")
    return review


def disposition(reviews: tuple[Review, ...]) -> Review | None:
    """The decision in force: the latest one."""
    return reviews[-1] if reviews else None
