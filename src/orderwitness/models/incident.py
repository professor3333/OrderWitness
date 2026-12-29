"""The incident manifest: everything needed to start one investigation."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from orderwitness.models.base import StrictModel
from orderwitness.models.signature import FailureSignature

_GIT_SHA = re.compile(r"[0-9a-f]{40}")
_IMAGE_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_VERSION = re.compile(r"\d+\.\d+(\.\d+)?")
_PLUGIN_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-]*")
_REPOSITORY = re.compile(r"https://[A-Za-z0-9.\-]+/[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+")
_MAX_NODE_ID_LENGTH = 1024
_ENV_NAME = re.compile(r"[A-Z_][A-Z0-9_]{0,63}")
_MAX_ENV_VARS = 32
_MAX_ENV_VALUE = 1024
_MAX_SOURCE_ROOTS = 8
_MAX_SOURCE_ROOT_LENGTH = 255
_DISTRIBUTION = re.compile(
    r"(?P<name>[A-Za-z0-9](?:[A-Za-z0-9._-]{0,126}[A-Za-z0-9])?)"
    r"==(?P<version>[A-Za-z0-9][A-Za-z0-9.!+_-]{0,63})"
)
_MAX_DISTRIBUTIONS = 64
# Names that look like credentials are denied by default; a project's test
# configuration should never need them. PASS covers PASSWORD, PASSWD, PASSPHRASE and
# names like DB_PASS; PWD covers DB_PWD and the shell's own PWD, which no project sets.
_CREDENTIAL_HINTS = (
    "TOKEN",
    "SECRET",
    "PASS",
    "PWD",
    "KEY",
    "CREDENTIAL",
    "AUTH",
    "COOKIE",
    "SESSION",
    "PRIVATE",
    "CERT",
)
# Names that change how the interpreter, pytest or the loader behave, or that the
# runner itself sets, cannot be declared by a project.
_RESERVED_PREFIXES = ("PYTHON", "PYTEST_", "LD_", "DYLD_", "OW_", "LC_")
_RESERVED_NAMES = frozenset({"PATH", "HOME", "LANG", "LANGUAGE", "TMPDIR", "SHELL", "USER"})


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


def looks_like_credential(name: str) -> bool:
    """Whether a variable name suggests a secret. Case-insensitive; denied by default."""
    upper = name.upper()
    return any(hint in upper for hint in _CREDENTIAL_HINTS)


def check_environment(environment: Mapping[str, str]) -> dict[str, str]:
    """Validate a project's declared test environment: plain, non-secret, non-reserved names."""
    if len(environment) > _MAX_ENV_VARS:
        raise ValueError(f"at most {_MAX_ENV_VARS} environment variables may be declared")
    for name, value in environment.items():
        if not _ENV_NAME.fullmatch(name):
            raise ValueError(f"environment name must be an uppercase identifier: {name!r}")
        if looks_like_credential(name):
            raise ValueError(f"environment name looks like a credential: {name!r}")
        if name in _RESERVED_NAMES or name.startswith(_RESERVED_PREFIXES):
            raise ValueError(f"environment name is reserved: {name!r}")
        if len(value) > _MAX_ENV_VALUE or any(ch in value for ch in "\x00\n\r"):
            raise ValueError(f"environment value for {name} is too long or not a single line")
    return dict(environment)


def split_distribution(distribution: str) -> tuple[str, str]:
    """The name and version of ``NAME==VERSION``."""
    match = _DISTRIBUTION.fullmatch(distribution)
    if match is None:
        raise ValueError(f"an installed distribution must be NAME==VERSION: {distribution!r}")
    return match["name"], match["version"]


def check_distributions(distributions: tuple[str, ...]) -> tuple[str, ...]:
    """Validate the project's own distributions: one version each, by normalized name."""
    if len(distributions) > _MAX_DISTRIBUTIONS:
        raise ValueError(f"at most {_MAX_DISTRIBUTIONS} installed distributions may be declared")
    names = [re.sub(r"[-_.]+", "-", split_distribution(d)[0]).lower() for d in distributions]
    if len(set(names)) != len(names):
        raise ValueError("installed distributions must not repeat a name")
    return distributions


def check_source_roots(roots: tuple[str, ...]) -> tuple[str, ...]:
    """Validate directories inside the project, each one plain ``PYTHONPATH`` entry."""
    if len(roots) > _MAX_SOURCE_ROOTS:
        raise ValueError(f"at most {_MAX_SOURCE_ROOTS} source roots may be declared")
    if len(set(roots)) != len(roots):
        raise ValueError("source roots must not repeat")
    for root in roots:
        plain = all(part not in ("", ".", "..") for part in root.split("/"))
        if not plain or ":" in root or not root.isprintable():
            raise ValueError(f"source root must be a plain path inside the project: {root!r}")
        if len(root) > _MAX_SOURCE_ROOT_LENGTH:
            raise ValueError(f"source root is longer than {_MAX_SOURCE_ROOT_LENGTH} characters")
    return roots


NodeId = Annotated[str, AfterValidator(_check_node_id)]
GitSha = Annotated[str, _pattern(_GIT_SHA, "a full 40-character lowercase git SHA")]
ImageDigest = Annotated[str, _pattern(_IMAGE_DIGEST, "an OCI digest 'sha256:<64 hex>'")]
Version = Annotated[str, _pattern(_VERSION, "a version such as 3.8 or 6.2.5")]
PluginName = Annotated[str, _pattern(_PLUGIN_NAME, "a pytest plugin name")]
RepositoryUrl = Annotated[str, _pattern(_REPOSITORY, "an https URL like https://host/owner/repo")]
HashSeed = Annotated[str, AfterValidator(_check_hash_seed)]
ProjectEnvironment = Annotated[dict[str, str], AfterValidator(check_environment)]
SourceRoots = Annotated[tuple[str, ...], AfterValidator(check_source_roots)]
Distributions = Annotated[tuple[str, ...], AfterValidator(check_distributions)]


class Provenance(StrEnum):
    """Where an incident's order came from."""

    CAPTURED = "captured"
    """Recorded from a real failing run."""
    RECONSTRUCTED = "reconstructed"
    """Built by a curator, not recorded from a run. Only clean replays say whether it holds."""


class Workspace(StrEnum):
    """Where the tests run, relative to the read-only source."""

    READ_ONLY = "read_only"
    """In the read-only source mount itself: a test that writes there fails."""
    SCRATCH_COPY = "scratch_copy"
    """In a writable copy of the source in the run's bounded scratch area.

    The source mount itself stays read-only, and the copy is discarded with the run.
    """


class RunnerConfig(StrictModel):
    """How the captured run executed. Replays must reproduce it exactly."""

    python_version: Version
    pytest_version: Version
    disabled_plugins: tuple[PluginName, ...] = ()
    hash_seed: HashSeed | None = None
    environment: ProjectEnvironment = Field(default_factory=dict)
    """Non-secret variables the project's tests need, as its own CI set them."""
    workspace: Workspace = Workspace.READ_ONLY
    source_roots: SourceRoots = ()
    """Project directories on the import path besides the root, in order, such as ``src``."""

    distributions: Distributions = ()
    """The project's own packages as installed in the run, each ``NAME==VERSION`` (ADR 0054)."""

    bare_command_line: bool = False
    """Whether tests see a bare ``pytest`` in ``sys.argv``, or the runner's options (ADR 0051)."""

    @model_serializer(mode="wrap")
    def _omit_later_defaults(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """Omit later fields left at their defaults, so earlier manifests keep their digests."""
        data: dict[str, Any] = handler(self)
        if self.workspace is Workspace.READ_ONLY:
            data.pop("workspace", None)
        if not self.source_roots:
            data.pop("source_roots", None)
        if not self.distributions:
            data.pop("distributions", None)
        if not self.bare_command_line:
            data.pop("bare_command_line", None)
        return data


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
