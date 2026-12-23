"""What a job ledger says about the hours before now, for ``ow report`` (ADR 0047): read only.

The report counts what happened in the period, and reads the queue, the leases and what is in
flight as they stand when it is made: a lease is renewed without an event, so the ledger cannot
say which leases were live at an earlier moment. From the receipts beside the ledger it reads only
timing, timeouts, whether a replay finished cleanly, the image, the pinned model, finish reasons,
retries and tokens. It never reads a guest's output, a model's text or a test's node ID.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Literal

from orderwitness.ledger.budget import Charge
from orderwitness.ledger.decisions import DecisionOutcome, DecisionReceipt, DecisionStore
from orderwitness.ledger.durable import DurableStore, ReceiptStoreError
from orderwitness.ledger.metered import ReceiptStore
from orderwitness.ledger.records import (
    Attempt,
    AttemptKind,
    AttemptState,
    EventKind,
    PublicationState,
    RunPhase,
    RunState,
)
from orderwitness.ledger.status import IN_FLIGHT, charge_text, dollars, utc
from orderwitness.ledger.store import Ledger
from orderwitness.models.base import StrictModel
from orderwitness.sandbox.receipt import RunReceipt
from orderwitness.telemetry.summary import nearest_rank

HOUR_MS = 3_600_000
UNANSWERED_AFTER_MS = 10 * 60_000
"""A publication dispatched longer ago than this with no answer recorded needs attention."""
RISE = 3
"""Replay failures need attention when they are at least this many more than the period before's,
and at least twice its share of replays."""

NOT_MEASURED = (
    "CPU time: no receipt records it",
    "refused model decisions and repeated tool calls: only a trace holds them (ow traces)",
    "the verifier's disagreement with a job's claim: the verifier records it, not the job ledger",
    "deliveries refused before they were stored, for their size, headers or signature",
)


class Concern(StrEnum):
    LEASE_EXPIRED = "lease_expired_in_flight"
    ATTEMPT_LOST = "attempt_lost"
    RECEIPT_MISSING = "receipt_missing"
    RECEIPT_ALTERED = "receipt_altered"
    REPLAYS_FAILING = "replay_failures_rose"
    PUBLICATION_UNANSWERED = "publication_unanswered"


class Attention(StrictModel):
    concern: Concern
    text: str


class Now(StrictModel):
    """The ledger as it stands when the report is made."""

    runs: dict[str, int]
    live_leases: int
    expired_in_flight: int
    waiting_for_fetch: int
    waiting_for_snapshot: int
    unanswered_publications: int


class Settled(StrictModel):
    """Attempts of one kind that settled in one state, and what they were charged."""

    kind: AttemptKind
    state: AttemptState
    attempts: int
    charged: Charge


class Replays(StrictModel):
    """Committed replays on one image."""

    image: str
    replays: int
    timed_out: int
    unfinished: int
    """Replays that did not finish cleanly for a reason other than their time limit."""
    p50_ms: int
    p95_ms: int


class Decisions(StrictModel):
    """Committed decisions asked of one pinned model."""

    model: str
    decisions: int
    outages: int
    finishes: dict[str, int]
    retries: int
    input_tokens: int
    output_tokens: int
    api_microusd: int
    p50_ms: int
    p95_ms: int


class PolicyRuns(StrictModel):
    """The runs admitted under one policy, by their verdict, or their phase while open."""

    policy_hash: str
    admitted: int
    outcomes: dict[str, int]


class Period(StrictModel):
    """What happened between ``since_ms`` and the report."""

    since_ms: int
    deliveries: dict[str, int]
    fetches: dict[str, int]
    snapshots: dict[str, int]
    admitted: int
    closed: dict[str, int]
    lease_claims: int
    cancellations: int
    settled: tuple[Settled, ...]
    replays: tuple[Replays, ...]
    decisions: tuple[Decisions, ...]
    approvals: int
    published: int
    policies: tuple[PolicyRuns, ...]


class Report(StrictModel):
    schema_version: Literal[1] = 1
    made_ms: int
    hours: int
    now: Now
    period: Period
    previous_replays: int
    """Committed replays in the period of the same length before this one."""
    previous_failures: int
    attention: tuple[Attention, ...]
    not_measured: tuple[str, ...] = NOT_MEASURED


@dataclass(frozen=True)
class Window:
    since_ms: int
    until_ms: int

    def holds(self, ms: int | None) -> bool:
        return ms is not None and self.since_ms <= ms < self.until_ms


@dataclass(frozen=True)
class Stores:
    """The receipts beside a ledger, where they exist: reading never creates a directory."""

    replays: ReceiptStore | None
    decisions: DecisionStore | None

    @classmethod
    def beside(cls, ledger: Path) -> Stores:
        replays = ledger.with_name(ledger.name + ".receipts")
        decisions = ledger.with_name(ledger.name + ".decisions")
        return cls(
            replays=ReceiptStore(replays) if replays.is_dir() else None,
            decisions=DecisionStore(decisions) if decisions.is_dir() else None,
        )


@dataclass
class _Read:
    """The receipts of one window's committed attempts, and the attempts whose receipt failed."""

    replays: list[RunReceipt]
    decisions: list[DecisionReceipt]
    missing: Counter[str]
    altered: Counter[str]


def build(ledger: Ledger, stores: Stores, *, hours: int) -> Report:
    """The report on the ``hours`` before the ledger's clock reads now."""
    if hours < 1:
        raise ValueError("a report covers at least one hour")
    made = ledger.now()
    window = Window(made - hours * HOUR_MS, made + 1)
    before = Window(window.since_ms - hours * HOUR_MS, window.since_ms)
    runs = ledger.runs()
    attempts = {run.run_id: ledger.attempts(run.run_id) for run in runs}
    settled = [a for found in attempts.values() for a in found if window.holds(a.settled_ms)]
    earlier = [a for found in attempts.values() for a in found if before.holds(a.settled_ms)]
    current, previous = _receipts(settled, stores), _receipts(earlier, stores)
    period = _period(ledger, runs, window, settled, current)
    attention = [
        *_expired(ledger, runs, attempts, made),
        *_lost(settled),
        *_receipt_problems(current),
        *_failing(current.replays, previous.replays),
        *_unanswered(ledger, made),
    ]
    return Report(
        made_ms=made,
        hours=hours,
        now=_now(ledger, runs, attempts, made),
        period=period,
        previous_replays=len(previous.replays),
        previous_failures=sum(1 for r in previous.replays if not r.completed),
        attention=tuple(attention),
    )


def _now(
    ledger: Ledger, runs: Sequence[RunState], attempts: dict[str, tuple[Attempt, ...]], made: int
) -> Now:
    live = [run for run in runs if _live(run, made)]
    expired = [
        run
        for run in runs
        if not _live(run, made) and any(a.state in IN_FLIGHT for a in attempts[run.run_id])
    ]
    return Now(
        runs=dict(sorted(Counter(run.phase.value for run in runs).items())),
        live_leases=len(live),
        expired_in_flight=len(expired),
        waiting_for_fetch=len(ledger.unfetched()),
        waiting_for_snapshot=len(ledger.unsnapshotted()),
        unanswered_publications=sum(
            1 for p in ledger.publications() if p.state is PublicationState.DISPATCHED
        ),
    )


def _live(run: RunState, made: int) -> bool:
    return (
        run.phase is not RunPhase.CLOSED
        and run.lease_until_ms is not None
        and run.lease_until_ms > made
    )


def _period(
    ledger: Ledger,
    runs: Sequence[RunState],
    window: Window,
    settled: Sequence[Attempt],
    read: _Read,
) -> Period:
    closed: Counter[str] = Counter()
    claims = 0
    for run in runs:
        for event in ledger.events(run.run_id):
            if not window.holds(event.at_ms):
                continue
            if event.kind is EventKind.CLOSED:
                closed[str(event.data()["verdict"])] += 1
            elif event.kind is EventKind.LEASE_CLAIMED:
                claims += 1
    admitted = [run for run in runs if window.holds(run.admitted_ms)]
    cancellations = [ledger.cancellation(run.run_id) for run in runs]
    return Period(
        since_ms=window.since_ms,
        deliveries=_tally(d.code.value for d in ledger.deliveries() if window.holds(d.received_ms)),
        fetches=_tally(f.code.value for f in ledger.fetches() if window.holds(f.fetched_ms)),
        snapshots=_tally(s.code.value for s in ledger.snapshots() if window.holds(s.attempted_ms)),
        admitted=len(admitted),
        closed=dict(sorted(closed.items())),
        lease_claims=claims,
        cancellations=sum(
            1 for c in cancellations if c is not None and window.holds(c.requested_ms)
        ),
        settled=_settled(settled),
        replays=_replays(read.replays),
        decisions=_decisions(read.decisions),
        approvals=sum(1 for a in ledger.approvals() if window.holds(a.approved_ms)),
        published=sum(1 for p in ledger.publications() if window.holds(p.published_ms)),
        policies=_policies(admitted),
    )


def _tally(values: Iterable[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def _settled(attempts: Sequence[Attempt]) -> tuple[Settled, ...]:
    groups: dict[tuple[AttemptKind, AttemptState], list[Attempt]] = defaultdict(list)
    for attempt in attempts:
        groups[(attempt.kind, attempt.state)].append(attempt)
    return tuple(
        Settled(
            kind=kind,
            state=state,
            attempts=len(group),
            charged=sum((a.actual or Charge() for a in group), Charge()),
        )
        for (kind, state), group in sorted(groups.items())
    )


def _receipts(attempts: Sequence[Attempt], stores: Stores) -> _Read:
    read = _Read(replays=[], decisions=[], missing=Counter(), altered=Counter())
    for attempt in attempts:
        if attempt.state is not AttemptState.COMMITTED:
            continue
        store: DurableStore[RunReceipt] | DurableStore[DecisionReceipt] | None
        if attempt.kind is AttemptKind.PROBE:
            store = stores.replays
        elif attempt.kind is AttemptKind.DECISION:
            store = stores.decisions
        else:
            continue
        try:
            stored = None if store is None else store.get(attempt.key)
        except ReceiptStoreError:
            read.altered[attempt.run_id] += 1
            continue
        if stored is None:
            read.missing[attempt.run_id] += 1
        elif stored[0] != attempt.receipt_digest:
            read.altered[attempt.run_id] += 1
        elif isinstance(stored[1], RunReceipt):
            read.replays.append(stored[1])
        else:
            read.decisions.append(stored[1])
    return read


def _ms(values: Sequence[int], percentile: int) -> int:
    return int(nearest_rank(values, percentile))


def _replays(receipts: Sequence[RunReceipt]) -> tuple[Replays, ...]:
    images: dict[str, list[RunReceipt]] = defaultdict(list)
    for receipt in receipts:
        images[receipt.image or "unknown"].append(receipt)
    return tuple(
        Replays(
            image=image,
            replays=len(group),
            timed_out=sum(1 for r in group if r.timed_out),
            unfinished=sum(1 for r in group if not r.timed_out and not r.completed),
            p50_ms=_ms([r.wall_ms for r in group], 50),
            p95_ms=_ms([r.wall_ms for r in group], 95),
        )
        for image, group in sorted(images.items())
    )


def _decisions(receipts: Sequence[DecisionReceipt]) -> tuple[Decisions, ...]:
    models: dict[str, list[DecisionReceipt]] = defaultdict(list)
    for receipt in receipts:
        models[receipt.pinned_model].append(receipt)
    return tuple(
        Decisions(
            model=model,
            decisions=len(group),
            outages=sum(1 for r in group if r.outcome is DecisionOutcome.OUTAGE),
            finishes=_tally(r.finish.value for r in group if r.finish is not None),
            retries=sum(r.retries for r in group),
            input_tokens=sum(r.usage.input_tokens for r in group),
            output_tokens=sum(r.usage.output_tokens for r in group),
            api_microusd=sum(r.api_microusd for r in group),
            p50_ms=_ms([r.wall_ms for r in group], 50),
            p95_ms=_ms([r.wall_ms for r in group], 95),
        )
        for model, group in sorted(models.items())
    )


def _policies(admitted: Sequence[RunState]) -> tuple[PolicyRuns, ...]:
    policies: dict[str, list[RunState]] = defaultdict(list)
    for run in admitted:
        policies[run.policy_hash].append(run)
    return tuple(
        PolicyRuns(
            policy_hash=policy,
            admitted=len(group),
            outcomes=_tally(
                run.verdict.value if run.verdict is not None else run.phase.value for run in group
            ),
        )
        for policy, group in sorted(policies.items())
    )


def _expired(
    ledger: Ledger,
    runs: Sequence[RunState],
    attempts: dict[str, tuple[Attempt, ...]],
    made: int,
) -> list[Attention]:
    found = []
    for run in runs:
        flying = Counter(a.state.value for a in attempts[run.run_id] if a.state in IN_FLIGHT)
        if not flying or _live(run, made):
            continue
        ended = (
            "no lease" if run.lease_until_ms is None else f"lease ended {utc(run.lease_until_ms)}"
        )
        held = " and ".join(
            f"{_count(n, 'attempt')} {state}" for state, n in sorted(flying.items())
        )
        found.append(
            Attention(
                concern=Concern.LEASE_EXPIRED,
                text=f"run {run.run_id} is {run.phase.value}, its {ended}, with {held}",
            )
        )
    return found


def _lost(settled: Sequence[Attempt]) -> list[Attention]:
    lost: dict[str, list[Attempt]] = defaultdict(list)
    for attempt in settled:
        if attempt.state is AttemptState.LOST:
            lost[attempt.run_id].append(attempt)
    return [
        Attention(
            concern=Concern.ATTEMPT_LOST,
            text=(
                f"run {run_id} lost {_count(len(group), 'attempt')}, charged at the worst case:"
                f" {charge_text(sum((a.actual or Charge() for a in group), Charge()))}"
            ),
        )
        for run_id, group in sorted(lost.items())
    ]


def _receipt_problems(read: _Read) -> list[Attention]:
    found = [
        Attention(
            concern=Concern.RECEIPT_MISSING,
            text=f"run {run_id}: {_count(n, 'committed attempt')} with no receipt beside it",
        )
        for run_id, n in sorted(read.missing.items())
    ]
    found += [
        Attention(
            concern=Concern.RECEIPT_ALTERED,
            text=(
                f"run {run_id}: {_count(n, 'committed attempt')} whose receipt is not the one"
                " the ledger committed"
            ),
        )
        for run_id, n in sorted(read.altered.items())
    ]
    return found


def _failing(current: Sequence[RunReceipt], previous: Sequence[RunReceipt]) -> list[Attention]:
    now = sum(1 for r in current if not r.completed)
    before = sum(1 for r in previous if not r.completed)
    if now < before + RISE:
        return []
    share = now / len(current)
    share_before = before / len(previous) if previous else 0.0
    if share < 2 * share_before:
        return []
    was = (
        f"{before} of {len(previous)} in the period before"
        if previous
        else "no replays in the period before"
    )
    return [
        Attention(
            concern=Concern.REPLAYS_FAILING,
            text=(
                f"{now} of {len(current)} replays timed out or did not finish cleanly,"
                f" against {was}"
            ),
        )
    ]


def _unanswered(ledger: Ledger, made: int) -> list[Attention]:
    return [
        Attention(
            concern=Concern.PUBLICATION_UNANSWERED,
            text=(
                f"check {p.check_digest[:12]} on {p.repository} at {p.sha[:12]} was dispatched"
                f" {utc(p.dispatched_ms)} and has no answer recorded"
            ),
        )
        for p in ledger.publications()
        if p.state is PublicationState.DISPATCHED and p.dispatched_ms <= made - UNANSWERED_AFTER_MS
    ]


def _count(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def render(report: Report) -> list[str]:
    """The report as lines for a terminal."""
    now, period = report.now, report.period
    lines = [
        f"Operating report: the {_count(report.hours, 'hour')} to {utc(report.made_ms)}",
        "Now",
        f"  runs: {_counts(now.runs) or 'none'}",
        f"  leases: {now.live_leases} live; {now.expired_in_flight} ended with attempts in flight",
        f"  deliveries waiting: {now.waiting_for_fetch} for a fetch,"
        f" {now.waiting_for_snapshot} for a snapshot",
        f"  publications with no answer recorded: {now.unanswered_publications}",
        f"In the period, since {utc(period.since_ms)}",
        f"  deliveries: {_counts(period.deliveries) or 'none'}",
        f"  fetches: {_counts(period.fetches) or 'none'}",
        f"  snapshots: {_counts(period.snapshots) or 'none'}",
        f"  runs: {period.admitted} admitted; closed: {_counts(period.closed) or 'none'}",
        f"  leases: {_count(period.lease_claims, 'claim')};"
        f" {_count(period.cancellations, 'cancellation')} requested",
        "  attempts settled:" + ("" if period.settled else " none"),
        *(
            f"    {s.attempts} {s.kind.value} {s.state.value}:"
            f" {charge_text(s.charged) or 'nothing charged'}"
            for s in period.settled
        ),
        "  replays by image:" + ("" if period.replays else " none"),
        *(
            f"    {r.image[:19]}  {_count(r.replays, 'replay')}, {r.timed_out} timed out,"
            f" {r.unfinished} unfinished; p50 {_seconds(r.p50_ms)}, p95 {_seconds(r.p95_ms)}"
            for r in period.replays
        ),
        "  decisions by model:" + ("" if period.decisions else " none"),
        *(_decision_line(d) for d in period.decisions),
        f"  checks: {period.approvals} approved, {period.published} published",
        "  runs admitted by policy:" + ("" if period.policies else " none"),
        *(f"    {p.policy_hash[:12]}  {_counts(p.outcomes)}" for p in period.policies),
        f"  replays in the period before: {report.previous_replays},"
        f" {report.previous_failures} of them timed out or unfinished",
    ]
    if report.attention:
        lines.append(f"Needs attention ({len(report.attention)})")
        lines += [f"  - {item.text}" for item in report.attention]
    else:
        lines.append("Nothing needs attention")
    lines.append("Not measured here:")
    lines += [f"  - {item}" for item in report.not_measured]
    return lines


def _decision_line(d: Decisions) -> str:
    finishes = _counts(d.finishes) or "none"
    cost = f", {dollars(d.api_microusd)}" if d.api_microusd else ""
    return (
        f"    {d.model}  {_count(d.decisions, 'decision')}, {d.outages} outages,"
        f" finished {finishes}, {_count(d.retries, 'retry', 'retries')};"
        f" {d.input_tokens} input and {d.output_tokens} output tokens{cost};"
        f" p50 {_seconds(d.p50_ms)}, p95 {_seconds(d.p95_ms)}"
    )


def _counts(counts: dict[str, int]) -> str:
    return ", ".join(f"{n} {name}" for name, n in counts.items())


def _seconds(ms: int) -> str:
    return f"{ms} ms" if ms < 1_000 else f"{ms / 1000:.1f} s"
