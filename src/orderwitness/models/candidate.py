"""A frozen claim that the controller submits for independent verification."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, model_validator

from orderwitness.models.base import StrictModel
from orderwitness.models.handle import StateHandle, is_placebo
from orderwitness.models.incident import ImageDigest, IncidentManifest, NodeId

_SHA256 = re.compile(r"[0-9a-f]{64}")


def _check_sha256(value: str) -> str:
    if not _SHA256.fullmatch(value):
        raise ValueError("must be a lowercase SHA-256 hex digest")
    return value


Sha256Hex = Annotated[str, AfterValidator(_check_sha256)]


class Candidate(StrictModel):
    """Polluter, victim and handle for one incident, pinned to a source tree and an image.

    The controller freezes a candidate; only the verifier, which re-checks the
    tree and image and runs every arm itself, can turn it into a verdict.
    """

    schema_version: Literal[1]
    incident: IncidentManifest
    polluter: NodeId
    handle: StateHandle
    project_tree: Sha256Hex
    image: ImageDigest

    @model_validator(mode="after")
    def _check_claim(self) -> Self:
        if self.polluter not in self.incident.predecessors:
            raise ValueError("polluter must be a predecessor of the incident's victim")
        if is_placebo(self.handle):
            raise ValueError("the sham's placebo key cannot be the handle under test")
        return self

    def digest(self) -> str:
        """SHA-256 of the canonical JSON form."""
        canonical = json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True
        )
        return hashlib.sha256(canonical.encode()).hexdigest()
