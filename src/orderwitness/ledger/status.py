"""What a ledger says about its runs, for ``ow status``: read, never written.

Every line comes from the ledger alone: a run's binding, its lease, what it spent and holds
reserved, its attempts, a cancellation request and its events. Events carry digests and
charges, never guest output or state values, so the event log is shown as it is.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime

from orderwitness.ledger.budget import Charge
from orderwitness.ledger.records import (
    Attempt,
    AttemptState,
    Delivery,
    DeliveryAnswer,
    EventKind,
    FetchCode,
    IntakeCode,
    LedgerEvent,
    RunPhase,
    RunState,
    SnapshotCode,
)
from orderwitness.ledger.store import Ledger

IN_FLIGHT = frozenset({AttemptState.RESERVED, AttemptState.DISPATCHED})

_UNITS = (
    ("executions", "replay", "replays"),
    ("decisions", "decision", "decisions"),
    ("tool_calls", "tool call", "tool calls"),
    ("input_tokens", "input token", "input tokens"),
    ("output_tokens", "output token", "output tokens"),
)


def overview(ledger: Ledger) -> list[str]:
    """One line per run, in the order they were admitted."""
    runs = ledger.runs()
    if not runs:
        return ["no runs"]
    lines = [f"{len(runs)} {'run' if len(runs) == 1 else 'runs'}"]
    for run in runs:
        lines.append(
            f"  {run.run_id}  {_state(ledger, run)}; {run.spent.executions} of"
            f" {run.limits.executions} replays and {run.spent.decisions} of"
            f" {run.limits.decisions} decisions spent; admitted {utc(run.admitted_ms)}"
        )
    return lines


def delivery_lines(ledger: Ledger) -> list[str]:
    """One line per stored webhook delivery, in the order received (ADR 0031)."""
    deliveries = ledger.deliveries()
    if not deliveries:
        return ["no deliveries"]
    counts = Counter(delivery.answer for delivery in deliveries)
    tally = ", ".join(f"{counts[answer]} {answer}" for answer in DeliveryAnswer if counts[answer])
    noun = "delivery" if len(deliveries) == 1 else "deliveries"
    lines = [f"{len(deliveries)} {noun}: {tally}"]
    for delivery in deliveries:
        said = delivery.answer.value
        if delivery.code.value != said:
            said += f", {delivery.code}"
        line = (
            f"  {utc(delivery.received_ms)}  installation {delivery.installation}  "
            f"{delivery.delivery_id}  {delivery.event}: {said}: {delivery.reason}"
        )
        if delivery.sha is not None:
            line += f" (repository {delivery.repository_id}, commit {delivery.sha[:12]})"
        lines.append(line)
        if delivery.code is IntakeCode.RECORDED:
            fetched = ledger.fetch(delivery.installation, delivery.delivery_id)
            if fetched is None:
                lines.append("    not fetched yet")
            else:
                lines.append(
                    f"    fetched {utc(fetched.fetched_ms)}: {fetched.code}: {fetched.reason}"
                )
                if fetched.code is FetchCode.CAPTURED:
                    lines.append(_snapshot_line(ledger, delivery))
    return lines


def _snapshot_line(ledger: Ledger, delivery: Delivery) -> str:
    """The latest attempt to snapshot a captured delivery's commit (ADR 0036)."""
    taken = None
    if delivery.repository_id is not None and delivery.sha is not None:
        taken = ledger.snapshot(delivery.repository_id, delivery.sha)
    if taken is None:
        return "    commit not snapshotted yet"
    line = f"    snapshot {utc(taken.attempted_ms)}: {taken.code}: {taken.reason}"
    if taken.tree_sha256 is not None:
        line += f" (tree {taken.tree_sha256[:16]})"
    elif taken.code is SnapshotCode.REFUSED:
        line += ", tried again by the next ow snapshot"
    return line


def check_lines(ledger: Ledger) -> list[str]:
    """Each check approved for publishing, with its approvals and what was posted (ADR 0035)."""
    approvals = ledger.approvals()
    if not approvals:
        return ["no checks approved"]
    digests = list(dict.fromkeys(approval.check_digest for approval in approvals))
    noun = "check" if len(digests) == 1 else "checks"
    lines = [f"{len(digests)} {noun} approved"]
    now = ledger.now()
    for check_digest in digests:
        given = [a for a in approvals if a.check_digest == check_digest]
        latest = given[-1]
        lines.append(f"  check {check_digest[:12]}  {latest.repository} at {latest.sha[:12]}")
        for approval in given:
            state = "in force" if approval is latest and approval.in_force(now) else "ended"
            lines.append(
                f"    approved {utc(approval.approved_ms)} by {approval.approver}, until"
                f" {utc(approval.expires_ms)} ({state})"
            )
        publication = ledger.publication(check_digest)
        if publication is None:
            lines.append("    not published")
        elif publication.published_ms is None:
            lines.append(
                f"    dispatched {utc(publication.dispatched_ms)}, not known to be published:"
                " publish-check looks for it before posting again"
            )
        else:
            where = publication.html_url or f"check run {publication.check_run_id}"
            lines.append(f"    published {utc(publication.published_ms)}: {where}")
    return lines


def describe(ledger: Ledger, run_id: str) -> list[str]:
    """Everything the ledger holds about one run, except its event log."""
    run = ledger.run(run_id)
    attempts = ledger.attempts(run_id)
    lines = [
        f"run {run.run_id}: {_state(ledger, run)}",
        f"  job:       {run.job_key}, tenant {run.tenant}",
        f"  source:    {run.source_sha}",
        f"  image:     {run.image}",
        f"  policy:    {run.policy_hash}",
        f"  admitted:  {utc(run.admitted_ms)}; searching until {utc(run.search_deadline_ms)};"
        f" deadline {utc(run.deadline_ms)}",
        f"  lease:     {_lease(ledger, run)}",
        f"  spent:     {_of(run.spent, run.limits)}",
        f"  reserved:  {charge_text(run.reserved) or 'nothing'}",
        f"  attempts:  {_attempts(attempts)}",
    ]
    for attempt in attempts:
        if attempt.state in IN_FLIGHT:
            when = attempt.dispatched_ms or attempt.reserved_ms
            lines.append(
                f"  in flight: {attempt.kind.value} {attempt.key}, {attempt.state.value}"
                f" {utc(when)}, worst case {charge_text(attempt.worst)}"
            )
    request = ledger.cancellation(run_id)
    if request is not None:
        lines.append(
            f"  cancel:    requested {utc(request.requested_ms)} under fence {request.fence}:"
            f" {request.reason}"
        )
    for event in ledger.events(run_id):
        if event.kind is EventKind.CLOSED:
            lines.append(f"  closed:    {utc(event.at_ms)}: {event.data()['reason']}")
    return lines


def event_lines(ledger: Ledger, run_id: str) -> list[str]:
    """The run's events, one line each, in order."""
    return [f"  {_event(event)}" for event in ledger.events(run_id)]


def utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def _state(ledger: Ledger, run: RunState) -> str:
    if run.phase is RunPhase.CLOSED:
        return f"closed as {'no verdict' if run.verdict is None else run.verdict.value}"
    parts = [run.phase.value]
    if run.lease_owner is not None and run.lease_until_ms is not None:
        if run.lease_until_ms > ledger.now():
            parts.append(f"held by {run.lease_owner} until {utc(run.lease_until_ms)}")
        else:
            parts.append(f"{run.lease_owner}'s lease ended {utc(run.lease_until_ms)}")
    if ledger.cancellation(run.run_id) is not None:
        parts.append("cancellation requested")
    return "; ".join(parts)


def _lease(ledger: Ledger, run: RunState) -> str:
    if run.lease_owner is None or run.lease_until_ms is None:
        return f"none; fence {run.fence}"
    status = "live" if run.lease_until_ms > ledger.now() else "ended"
    return f"{run.lease_owner}, fence {run.fence}, until {utc(run.lease_until_ms)} ({status})"


def _attempts(attempts: tuple[Attempt, ...]) -> str:
    if not attempts:
        return "none"
    states = Counter(attempt.state.value for attempt in attempts)
    kinds = Counter(attempt.kind.value for attempt in attempts)
    return (
        ", ".join(f"{n} {state}" for state, n in sorted(states.items()))
        + " ("
        + ", ".join(f"{n} {kind}" for kind, n in sorted(kinds.items()))
        + ")"
    )


def _of(used: Charge, limits: Charge) -> str:
    parts = [
        f"{getattr(used, field)} of {getattr(limits, field)} {plural}"
        for field, _, plural in _UNITS
    ]
    parts.append(f"{dollars(used.api_microusd)} of {dollars(limits.api_microusd)}")
    return ", ".join(parts)


def charge_text(charge: Charge | dict[str, int]) -> str:
    """A charge in words, leaving out every dimension it does not use; empty for nothing."""
    values = charge if isinstance(charge, dict) else charge.model_dump()
    parts = [
        f"{values[field]} {one if values[field] == 1 else plural}"
        for field, one, plural in _UNITS
        if values.get(field)
    ]
    if values.get("api_microusd"):
        parts.append(dollars(values["api_microusd"]))
    return ", ".join(parts)


def dollars(microusd: int) -> str:
    """Micro-dollars as dollars: cents when that is exact, else every digit."""
    if microusd % 10_000 == 0:
        return f"${microusd / 1_000_000:.2f}"
    return f"${microusd / 1_000_000:.6f}"


def _event(event: LedgerEvent) -> str:
    data = event.data()
    at = datetime.fromtimestamp(event.at_ms / 1000, UTC).strftime("%H:%M:%S.%f")[:-3]
    detail = event.attempt_key or ""
    match event.kind:
        case EventKind.ADMITTED:
            detail = f"job {data['job_key']}"
        case EventKind.LEASE_CLAIMED:
            detail = f"by {data['worker']} until {utc(data['until_ms'])}"
        case EventKind.PHASE_CHANGED:
            detail = f"{data['from']} -> {data['to']}"
        case EventKind.RESERVED:
            detail = f"{data['kind']} {event.attempt_key}, worst case {charge_text(data['worst'])}"
        case EventKind.COMMITTED:
            cost = charge_text(data["actual"]) or "nothing"
            receipt = data.get("receipt_digest")
            detail = f"{event.attempt_key}, cost {cost}"
            if receipt:
                detail += f", receipt {receipt[:12]}"
        case EventKind.RELEASED:
            detail = f"{event.attempt_key}, returned {charge_text(data['returned'])}"
        case EventKind.LOST:
            detail = f"{event.attempt_key}, charged {charge_text(data['charged'])} in full"
        case EventKind.CLOSED:
            detail = f"as {data['verdict']}: {data['reason']}"
    return f"{event.seq:>4}  {at}  fence {event.fence}  {event.kind.value}  {detail}".rstrip()
