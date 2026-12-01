"""The incident manifest: everything needed to start one investigation."""

from __future__ import annotations

import hashlib
import json
import re
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, model_validator

from orderwitness.models.base import StrictModel
from orderwitness.models.signature import FailureSignature

_GIT_SHA = re.compile(r"[0-9a-f]{40}")
_IMAGE_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_VERSION = re.compile(r"\d+\.\d+(\.\d+)?")
_PLUGIN_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-]*")
_REPOSITORY = re.compile(r"https://[A-Za-z0-9.\-]+/[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+")
_MAX_NODE_ID_LENGTH = 1024


def _pattern(regex: re.Pattern[str], description: str) -> AfterValidator:
    def check(value: str) -> str:
        if not regex.fullmatch(value):
            raise ValueError(f"must be {description}")
        return value

    return AfterValidator(check)


def _check_node_id(value: str) -> str:
    if not value or len(value) > _MAX_NODE_ID_LENGTH:
        raise ValueError(f"node ID must be 1-{_MAX_NODE_ID_LENGTH} characters")
    if value != value.strip() or value.startswith("-"):
        raise ValueError("node ID must not be padded or start with '-'")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value):
        raise ValueError("node ID must not contain control characters")
    return value


def _check_hash_seed(value: str) -> str:
    if value != "random" and not (value.isdecimal() and int(value) <= 4_294_967_295):
        raise ValueError("hash_seed must be 'random' or an integer in [0, 4294967295]")
    return value


NodeId = Annotated[str, AfterValidator(_check_node_id)]
GitSha = Annotated[str, _pattern(_GIT_SHA, "a full 40-character lowercase git SHA")]
ImageDigest = Annotated[str, _pattern(_IMAGE_DIGEST, "an OCI digest 'sha256:<64 hex>'")]
Version = Annotated[str, _pattern(_VERSION, "a version such as 3.8 or 6.2.5")]
PluginName = Annotated[str, _pattern(_PLUGIN_NAME, "a pytest plugin name")]
RepositoryUrl = Annotated[str, _pattern(_REPOSITORY, "an https URL like https://host/owner/repo")]
HashSeed = Annotated[str, AfterValidator(_check_hash_seed)]


class Provenance(StrEnum):
    """Where an incident's order came from."""

    CAPTURED = "captured"
    """Recorded from a real failing run."""
    RECONSTRUCTED = "reconstructed"
    """Built by a curator around a known pair; it still has to fail in a clean replay."""


class RunnerConfig(StrictModel):
    """How the captured run executed. Replays must reproduce it exactly."""

    python_version: Version
    pytest_version: Version
    disabled_plugins: tuple[PluginName, ...] = ()
    hash_seed: HashSeed | None = None


class IncidentManifest(StrictModel):
    """One failed serial pytest run on an exact revision.

    ``order`` is the actual node order the run executed, truncated at the
    victim: tests after the victim cannot have influenced it. It therefore ends
    with ``victim`` and holds at least one predecessor. ``provenance`` says
    whether that order was captured from a real run or reconstructed; ``None``
    means it was not recorded.
    """

    schema_version: Literal[1]
    repository: RepositoryUrl
    revision: GitSha
    image_digest: ImageDigest | None = None
    runner: RunnerConfig
    order: tuple[NodeId, ...] = Field(min_length=2)
    victim: NodeId
    signature: FailureSignature
    provenance: Provenance | None = None

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        if len(set(self.order)) != len(self.order):
            raise ValueError("order must not contain duplicate node IDs")
        if self.order[-1] != self.victim:
            raise ValueError("order must end with the victim")
        return self

    @property
    def predecessors(self) -> tuple[str, ...]:
        return self.order[:-1]

    def digest(self) -> str:
        """SHA-256 of the canonical JSON form; stable regardless of input key order."""
        canonical = json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True
        )
        return hashlib.sha256(canonical.encode()).hexdigest()
