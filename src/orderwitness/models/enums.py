"""Enumerations with stable wire values used in receipts, bundles and reports."""

from __future__ import annotations

from enum import StrEnum


class Phase(StrEnum):
    """pytest phase in which a report was produced."""

    SETUP = "setup"
    CALL = "call"
    TEARDOWN = "teardown"


class Outcome(StrEnum):
    """Raw outcome of one phase, as pytest reports it."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    XFAILED = "xfailed"
    XPASSED = "xpassed"


class ProbeResult(StrEnum):
    """Victim outcome of one replay, judged against the target failure signature.

    ``INVALID`` covers every run that cannot count as evidence: skips, xfails,
    collection or import errors, phase drift, a failing predecessor, missing or
    extra nodes, and resource kills.
    """

    PASS = "pass"  # noqa: S105 - a test outcome, not a credential
    TARGET_FAIL = "target_fail"
    OTHER_FAIL = "other_fail"
    INVALID = "invalid"


class Verdict(StrEnum):
    """Terminal state of an investigation. A timeout is an attempted outcome, not a verdict."""

    MECHANISM_SUPPORTED = "mechanism_supported"
    ORDER_WITNESS_ONLY = "order_witness_only"
    INCONCLUSIVE = "inconclusive"
    UNSUPPORTED = "unsupported"
    STALE = "stale"
    CANCELLED = "cancelled"
    POLICY_DENIED = "policy_denied"
