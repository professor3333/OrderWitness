"""What the in-guest script reports about an image, checked before anything uses it."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from orderwitness.sandbox import ContainerRunner

GUEST_SCRIPT = Path(__file__).resolve().parent / "guest" / "ow_inventory.py"
MAX_READING_BYTES = 4 * 1024 * 1024
"""A larger reading is refused; the largest recipe image lists a few hundred packages."""
READ_TIMEOUT_S = 60.0
MAX_PACKAGES = 5000

Name = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,127}$")]
Version = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9.+~:!_-]{0,127}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class Distribution(_Strict):
    """A Python distribution, by the ``Name`` and ``Version`` in its metadata."""

    name: Name
    version: Version


class DebianPackage(_Strict):
    """An installed Debian package and the source package it was built from."""

    name: Name
    version: Version
    architecture: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]{1,32}$")]
    source: Name
    source_version: Version


class OperatingSystem(_Strict):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9._-]{0,32}$")]
    version_id: Annotated[str, StringConstraints(pattern=r"^[0-9.]{0,16}$")]


class Reading(_Strict):
    """Everything installed in one image, as read from inside it."""

    inventory_version: Literal[1]
    python: Annotated[str, StringConstraints(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]
    machine: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,32}$")]
    os: OperatingSystem
    distributions: tuple[Distribution, ...] = Field(max_length=MAX_PACKAGES)
    debian: tuple[DebianPackage, ...] = Field(max_length=MAX_PACKAGES)


def read_image(runner: ContainerRunner, *, timeout_s: float = READ_TIMEOUT_S) -> Reading:
    """Run the inventory script in ``runner``'s image, in the replay boundary, and check it."""
    output = runner.run_script(
        GUEST_SCRIPT.read_bytes(), timeout_s=timeout_s, max_bytes=MAX_READING_BYTES
    )
    return Reading.model_validate_json(output)
