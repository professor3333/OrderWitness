"""Typed refusals. The ledger never half-applies a write: each error leaves it unchanged."""

from __future__ import annotations


class LedgerError(Exception):
    """Base class; ``code`` is a stable, machine-readable reason."""

    code = "LEDGER"


class UnknownRunError(LedgerError):
    code = "INVALID_REF"


class RunClosedError(LedgerError):
    code = "CLOSED"


class AdmissionConflictError(LedgerError):
    """The job key is already admitted, bound to different inputs."""

    code = "CONFLICT"


class LeaseHeldError(LedgerError):
    """Another worker holds a live lease on the run."""

    code = "LEASE_HELD"


class StaleLeaseError(LedgerError):
    """The writer's lease expired or a newer fence superseded it."""

    code = "STALE"


class PhaseError(LedgerError):
    """The run's phase does not allow this change."""

    code = "PHASE"


class BudgetExceededError(LedgerError):
    """The worst case does not fit in what remains."""

    code = "BUDGET"

    def __init__(self, message: str, dimensions: tuple[str, ...]) -> None:
        super().__init__(message)
        self.dimensions = dimensions


class DeadlineExceededError(LedgerError):
    code = "TIMEOUT"


class CancelledError(LedgerError):
    """The run has a cancellation request, so nothing more is reserved for it (ADR 0027)."""

    code = "CANCELLED"


class AttemptError(LedgerError):
    """An unknown attempt, one in the wrong state, or a dispatch key reused for another action."""

    code = "ATTEMPT"


class BindingMismatchError(LedgerError):
    """A resuming worker brought another source, image or policy than the run was admitted with."""

    code = "STALE"


class LedgerIntegrityError(LedgerError):
    """The database itself refused the write: a constraint or trigger fired."""

    code = "INTEGRITY"


class DeliveryConflictError(LedgerError):
    """A delivery ID already stored arrived again with another body (ADR 0031)."""

    code = "CONFLICT"
