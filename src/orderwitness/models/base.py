"""Base class shared by every OrderWitness schema."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    """Immutable schema that rejects unknown fields and never coerces types.

    Receipts, manifests and tool actions cross trust boundaries. A silently
    coerced or ignored field is a correctness bug there, so validation is strict
    everywhere rather than opt-in per model.
    """

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
