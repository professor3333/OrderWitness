"""Budgets as integer vectors: what a job may spend, what it has spent, what it holds reserved.

Every quantity is a non-negative integer, so sums are exact and the database can
check them. Money is counted in micro-dollars.
"""

from __future__ import annotations

from typing import Self

from pydantic import Field, model_validator

from orderwitness.models.base import StrictModel

DIMENSIONS = (
    "decisions",
    "executions",
    "tool_calls",
    "input_tokens",
    "output_tokens",
    "api_microusd",
)
"""The charge's dimensions, in a fixed order shared with the database columns."""


class Charge(StrictModel):
    """An amount in every budget dimension."""

    decisions: int = Field(default=0, ge=0)
    """Model decisions, each one call to the decision model."""
    executions: int = Field(default=0, ge=0)
    """Replays: one fresh guest process running one exact order."""
    tool_calls: int = Field(default=0, ge=0)
    """Calls to any tool, executions included."""
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    api_microusd: int = Field(default=0, ge=0)
    """Hosted-model spend in millionths of a US dollar."""

    @classmethod
    def probe(cls) -> Self:
        """One replay in a fresh guest, requested through the probe tool."""
        return cls(executions=1, tool_calls=1)

    @classmethod
    def read(cls) -> Self:
        """One read-only tool call: locate, read or evidence."""
        return cls(tool_calls=1)

    @classmethod
    def decision(cls, *, input_tokens: int, max_output_tokens: int, api_microusd: int = 0) -> Self:
        """One model call, at the most it can cost: its prompt and every token it may write."""
        return cls(
            decisions=1,
            input_tokens=input_tokens,
            output_tokens=max_output_tokens,
            api_microusd=api_microusd,
        )

    def amounts(self) -> tuple[int, ...]:
        return tuple(getattr(self, name) for name in DIMENSIONS)

    @classmethod
    def of(cls, amounts: tuple[int, ...] | list[int]) -> Self:
        if len(amounts) != len(DIMENSIONS):
            raise ValueError(f"a charge has {len(DIMENSIONS)} dimensions, got {len(amounts)}")
        return cls(**dict(zip(DIMENSIONS, amounts, strict=True)))

    def __add__(self, other: Charge) -> Charge:
        return Charge.of([a + b for a, b in zip(self.amounts(), other.amounts(), strict=True)])

    def __sub__(self, other: Charge) -> Charge:
        """The difference; a dimension that would go negative is an error, never clamped."""
        short = self.short_of(other)
        if short:
            raise ValueError(f"cannot subtract more than there is in: {', '.join(short)}")
        return Charge.of([a - b for a, b in zip(self.amounts(), other.amounts(), strict=True)])

    def covers(self, other: Charge) -> bool:
        """At least ``other`` in every dimension."""
        return not self.short_of(other)

    def short_of(self, other: Charge) -> tuple[str, ...]:
        """The dimensions in which this amount is smaller than ``other``."""
        return tuple(
            name
            for name, mine, theirs in zip(DIMENSIONS, self.amounts(), other.amounts(), strict=True)
            if mine < theirs
        )

    @property
    def is_zero(self) -> bool:
        return not any(self.amounts())


ZERO = Charge()


class Budget(StrictModel):
    """The ceilings a job is admitted with. They never change after admission."""

    limits: Charge
    deadline_ms: int = Field(gt=0)
    """End-to-end wall time, from admission."""
    verifier_reserve_ms: int = Field(ge=0)
    """The end of the deadline kept for the verifier: nothing new is reserved inside it."""

    @model_validator(mode="after")
    def _reserve_fits(self) -> Self:
        if self.verifier_reserve_ms >= self.deadline_ms:
            raise ValueError("the verifier's reserve must leave time for the search")
        return self


DEFAULT_BUDGET = Budget(
    limits=Charge(
        decisions=12,
        executions=24,
        tool_calls=48,
        input_tokens=32_000,
        output_tokens=3_000,
        api_microusd=150_000,
    ),
    deadline_ms=20 * 60 * 1000,
    verifier_reserve_ms=5 * 60 * 1000,
)
"""The blueprint's default job: 12 decisions, 24 executions, 48 tool calls, 32k input and
3k output tokens, $0.15, 20 minutes, the last 5 of them kept for the verifier."""
