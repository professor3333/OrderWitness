"""The paired comparison of two arms on the same incidents (ADR 0049).

A table of outcomes holds one row per attempt: an arm on an incident, with a seed. The analysis
scores each arm on each positive incident as the share of its seeds that end with a mechanism
the verifier supports, and compares the two arms incident by incident. Its interval comes from a
percentile bootstrap over repositories, and its decision from that interval and a margin
declared in advance. Nothing here judges a row: if a row says the verifier supported a
mechanism, that is taken as given.
"""

from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict
from collections.abc import Sequence
from enum import StrEnum
from typing import Literal, Self

from pydantic import Field, model_validator

from orderwitness.models.base import StrictModel
from orderwitness.models.enums import Verdict

RESAMPLES = 10_000
CONFIDENCE = 0.95


class ComparisonError(ValueError):
    """The outcomes cannot be compared as asked."""


class Kind(StrEnum):
    POSITIVE = "positive"
    CONTROL = "control"


class Claim(StrEnum):
    """What an attempt ended by claiming."""

    MECHANISM = "mechanism"
    ORDER_WITNESS = "order_witness"
    NONE = "none"


class Outcome(StrictModel):
    """One attempt of one arm on one incident."""

    incident: str = Field(min_length=1)
    repository: str = Field(min_length=1)
    kind: Kind
    arm: str = Field(min_length=1)
    seed: int = Field(ge=0)
    claim: Claim
    verdict: Verdict | None
    """The verifier's verdict on the claim, or None when nothing was sent to it."""
    replays: int = Field(ge=0)
    runner_s: float = Field(ge=0)
    decisions: int = Field(ge=0)
    api_microusd: int = Field(ge=0)
    evidence: str | None = None
    """Where the verdict is recorded, such as a signed verdict's path."""

    @model_validator(mode="after")
    def _only_a_claimed_mechanism_is_supported(self) -> Self:
        if self.verdict is Verdict.MECHANISM_SUPPORTED and self.claim is not Claim.MECHANISM:
            raise ValueError("only a mechanism claim can have a supported mechanism")
        return self

    @property
    def supported(self) -> bool:
        return self.claim is Claim.MECHANISM and self.verdict is Verdict.MECHANISM_SUPPORTED


class Outcomes(StrictModel):
    schema_version: Literal[1]
    outcomes: tuple[Outcome, ...]


class Decision(StrEnum):
    BENEFIT = "benefit"
    BENEFIT_BELOW_MARGIN = "benefit_below_margin"
    NO_WORTHWHILE_BENEFIT = "no_worthwhile_benefit"
    INCONCLUSIVE = "inconclusive"


class Interval(StrictModel):
    lower: float
    upper: float


class ArmSummary(StrictModel):
    arm: str
    supported: float
    """The sum of the arm's scores over the positives: supported mechanisms, seeds averaged."""
    rate: float
    attempts: int
    refused: int
    """Mechanism claims on positives that the verifier did not support."""
    witnesses: int
    no_claim: int
    replays: int
    runner_s: float
    api_microusd: int
    replays_per_success: float | None
    runner_s_per_success: float | None
    microusd_per_success: float | None
    control_claims: int
    """Controls on which some attempt of the arm claimed a mechanism: false claims."""
    control_supported: int
    """Controls on which the verifier supported such a claim; any is an oracle failure."""
    control_claims_upper: float | None
    """A one-sided upper bound on the rate of false claims, None without controls."""


class Discordant(StrictModel):
    treatment_higher: int
    control_higher: int
    both_supported: int
    neither_supported: int
    tied_partial: int


class RepositoryRow(StrictModel):
    repository: str
    incidents: int
    treatment: float
    control: float


class LeftOut(StrictModel):
    repository: str
    estimate: float | None
    """The estimate without this repository, None when no incident is left."""


class Comparison(StrictModel):
    schema_version: Literal[1] = 1
    treatment: str
    control: str
    margin: float
    seed: int
    resamples: int
    confidence: float
    positives: int
    repositories: int
    controls: int
    arms: tuple[ArmSummary, ArmSummary]
    difference: float
    interval: Interval
    decision: Decision
    discordant: Discordant
    by_repository: tuple[RepositoryRow, ...]
    leave_one_out: tuple[LeftOut, ...]
    replays_median_difference: float
    replays_interval: Interval
    runner_s_median_difference: float
    runner_s_interval: Interval


def binomial_upper(k: int, n: int, confidence: float = CONFIDENCE) -> float:
    """The one-sided Clopper-Pearson upper bound for ``k`` events in ``n`` trials."""
    if n < 1 or not 0 <= k <= n:
        raise ComparisonError(f"no bound for {k} events in {n} trials")
    if k == n:
        return 1.0
    alpha = 1 - confidence

    def at_most_k(p: float) -> float:
        return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))

    low, high = k / n, 1.0
    for _ in range(200):
        middle = (low + high) / 2
        if at_most_k(middle) > alpha:
            low = middle
        else:
            high = middle
    return high


def percentile_interval(values: Sequence[float], confidence: float = CONFIDENCE) -> Interval:
    """The percentile interval of ``values``, by the positions ADR 0049 fixes."""
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        raise ComparisonError("no resamples to take an interval from")
    alpha = 1 - confidence
    lower = math.floor(count * alpha / 2)
    upper = math.ceil(count * (1 - alpha / 2)) - 1
    return Interval(lower=ordered[lower], upper=ordered[max(lower, upper)])


def decide(interval: Interval, margin: float) -> Decision:
    above_zero = interval.lower > 0
    reaches_margin = interval.upper >= margin
    if above_zero:
        return Decision.BENEFIT if reaches_margin else Decision.BENEFIT_BELOW_MARGIN
    return Decision.INCONCLUSIVE if reaches_margin else Decision.NO_WORTHWHILE_BENEFIT


class _Incident:
    """One incident's attempts, by arm."""

    def __init__(self, name: str, repository: str, kind: Kind) -> None:
        self.name = name
        self.repository = repository
        self.kind = kind
        self.attempts: dict[str, list[Outcome]] = defaultdict(list)

    def score(self, arm: str) -> float:
        rows = self.attempts[arm]
        return sum(row.supported for row in rows) / len(rows)

    def mean(self, arm: str, field: Literal["replays", "runner_s"]) -> float:
        rows = self.attempts[arm]
        return sum(float(getattr(row, field)) for row in rows) / len(rows)


def _incidents(outcomes: Sequence[Outcome], arms: tuple[str, str]) -> list[_Incident]:
    found: dict[str, _Incident] = {}
    seeds: set[tuple[str, str, int]] = set()
    for row in outcomes:
        incident = found.setdefault(row.incident, _Incident(row.incident, row.repository, row.kind))
        if (incident.repository, incident.kind) != (row.repository, row.kind):
            raise ComparisonError(f"{row.incident} has more than one repository or kind")
        if (row.incident, row.arm, row.seed) in seeds:
            raise ComparisonError(f"{row.incident}: {row.arm} repeats seed {row.seed}")
        seeds.add((row.incident, row.arm, row.seed))
        if row.arm in arms:
            incident.attempts[row.arm].append(row)
    for incident in found.values():
        for arm in arms:
            if not incident.attempts[arm]:
                raise ComparisonError(f"{incident.name} has no outcome for {arm}")
    return sorted(found.values(), key=lambda incident: incident.name)


def _per_success(total: float, successes: float) -> float | None:
    return None if successes == 0 else total / successes


def _summary(
    arm: str, positives: list[_Incident], controls: list[_Incident], *, confidence: float
) -> ArmSummary:
    rows = [row for incident in positives for row in incident.attempts[arm]]
    supported = sum(incident.score(arm) for incident in positives)
    replays = sum(row.replays for row in rows)
    runner_s = sum(row.runner_s for row in rows)
    spend = sum(row.api_microusd for row in rows)
    claimed = [
        incident
        for incident in controls
        if any(row.claim is Claim.MECHANISM for row in incident.attempts[arm])
    ]
    return ArmSummary(
        arm=arm,
        supported=supported,
        rate=supported / len(positives),
        attempts=len(rows),
        refused=sum(row.claim is Claim.MECHANISM and not row.supported for row in rows),
        witnesses=sum(row.claim is Claim.ORDER_WITNESS for row in rows),
        no_claim=sum(row.claim is Claim.NONE for row in rows),
        replays=replays,
        runner_s=runner_s,
        api_microusd=spend,
        replays_per_success=_per_success(replays, supported),
        runner_s_per_success=_per_success(runner_s, supported),
        microusd_per_success=_per_success(spend, supported),
        control_claims=len(claimed),
        control_supported=sum(
            any(row.supported for row in incident.attempts[arm]) for incident in controls
        ),
        control_claims_upper=(
            binomial_upper(len(claimed), len(controls), confidence) if controls else None
        ),
    )


def _discordant(positives: list[_Incident], treatment: str, control: str) -> Discordant:
    counts = {"treatment": 0, "control": 0, "both": 0, "neither": 0, "tied": 0}
    for incident in positives:
        t, c = incident.score(treatment), incident.score(control)
        if t > c:
            counts["treatment"] += 1
        elif c > t:
            counts["control"] += 1
        elif t == 1:
            counts["both"] += 1
        elif t == 0:
            counts["neither"] += 1
        else:
            counts["tied"] += 1
    return Discordant(
        treatment_higher=counts["treatment"],
        control_higher=counts["control"],
        both_supported=counts["both"],
        neither_supported=counts["neither"],
        tied_partial=counts["tied"],
    )


def compare(
    outcomes: Sequence[Outcome],
    *,
    treatment: str,
    control: str,
    margin: float,
    seed: int,
    resamples: int = RESAMPLES,
    confidence: float = CONFIDENCE,
) -> Comparison:
    """Compare ``treatment`` with ``control`` on every incident of ``outcomes``."""
    if treatment == control:
        raise ComparisonError("the treatment and the control must be different arms")
    if not 0 < margin <= 1:
        raise ComparisonError("the margin must be above 0 and at most 1")
    if not 0 < confidence < 1:
        raise ComparisonError("the confidence must be between 0 and 1")
    if resamples < 1:
        raise ComparisonError("at least one resample is needed")
    incidents = _incidents(outcomes, (treatment, control))
    positives = [incident for incident in incidents if incident.kind is Kind.POSITIVE]
    controls = [incident for incident in incidents if incident.kind is Kind.CONTROL]
    if not positives:
        raise ComparisonError("there are no positive incidents to compare on")

    clusters: dict[str, list[_Incident]] = defaultdict(list)
    for incident in positives:
        clusters[incident.repository].append(incident)
    repositories = sorted(clusters)

    def difference(incident: _Incident) -> float:
        return incident.score(treatment) - incident.score(control)

    def gap(incident: _Incident, field: Literal["replays", "runner_s"]) -> float:
        return incident.mean(treatment, field) - incident.mean(control, field)

    differences = {name: [difference(i) for i in clusters[name]] for name in repositories}
    replays = {name: [gap(i, "replays") for i in clusters[name]] for name in repositories}
    seconds = {name: [gap(i, "runner_s") for i in clusters[name]] for name in repositories}

    def mean_of(names: Sequence[str]) -> float:
        values = [value for name in names for value in differences[name]]
        return sum(values) / len(values)

    rng = random.Random(seed)  # noqa: S311 - a declared, reproducible draw, not a secret
    estimates, replay_medians, second_medians = [], [], []
    for _ in range(resamples):
        drawn = [repositories[rng.randrange(len(repositories))] for _ in repositories]
        estimates.append(mean_of(drawn))
        replay_medians.append(statistics.median(v for name in drawn for v in replays[name]))
        second_medians.append(statistics.median(v for name in drawn for v in seconds[name]))

    interval = percentile_interval(estimates, confidence)
    decision = decide(interval, margin)
    left_out = tuple(
        LeftOut(
            repository=name,
            estimate=mean_of([other for other in repositories if other != name])
            if len(repositories) > 1
            else None,
        )
        for name in repositories
    )
    return Comparison(
        treatment=treatment,
        control=control,
        margin=margin,
        seed=seed,
        resamples=resamples,
        confidence=confidence,
        positives=len(positives),
        repositories=len(repositories),
        controls=len(controls),
        arms=(
            _summary(treatment, positives, controls, confidence=confidence),
            _summary(control, positives, controls, confidence=confidence),
        ),
        difference=mean_of(repositories),
        interval=interval,
        decision=decision,
        discordant=_discordant(positives, treatment, control),
        by_repository=tuple(
            RepositoryRow(
                repository=name,
                incidents=len(clusters[name]),
                treatment=sum(i.score(treatment) for i in clusters[name]),
                control=sum(i.score(control) for i in clusters[name]),
            )
            for name in repositories
        ),
        leave_one_out=left_out,
        replays_median_difference=statistics.median(v for n in repositories for v in replays[n]),
        replays_interval=percentile_interval(replay_medians, confidence),
        runner_s_median_difference=statistics.median(v for n in repositories for v in seconds[n]),
        runner_s_interval=percentile_interval(second_medians, confidence),
    )


def _number(value: float) -> str:
    return str(int(value)) if value == int(value) else f"{value:.2f}"


def _signed(value: float) -> str:
    return f"{value:+.3f}"


def _range(interval: Interval, form: str = "{:+.3f}") -> str:
    return f"[{form.format(interval.lower)}, {form.format(interval.upper)}]"


def _each(value: float | None, form: str) -> str:
    return "undefined" if value is None else form.format(value)


def _dollars(microusd: float | None) -> float | None:
    return None if microusd is None else microusd / 1_000_000


def render(comparison: Comparison) -> list[str]:
    """The comparison as lines for a terminal."""
    c = comparison
    percent = f"{c.confidence:.0%}"
    lines = [
        f"paired comparison: {c.treatment} against {c.control}, on {c.positives} positives from "
        f"{c.repositories} repositories and {c.controls} controls",
        f"  {'arm':<14}{'attempts':>9}{'supported':>10}{'rate':>8}{'refused':>9}"
        f"{'witness':>9}{'no claim':>10}{'replays':>9}{'runner s':>10}",
    ]
    for arm in c.arms:
        lines.append(
            f"  {arm.arm:<14}{arm.attempts:>9}{_number(arm.supported):>10}{arm.rate:>8.3f}"
            f"{arm.refused:>9}{arm.witnesses:>9}{arm.no_claim:>10}{arm.replays:>9}"
            f"{arm.runner_s:>10.1f}"
        )
    lines += [
        f"  difference {_signed(c.difference)}, {percent} interval {_range(c.interval)} over "
        f"{c.resamples} resamples of repositories (seed {c.seed}): {c.decision.value} "
        f"against a margin of {c.margin:g}",
    ]
    d = c.discordant
    lines.append(
        f"  incidents: {c.treatment} higher {d.treatment_higher}, {c.control} higher "
        f"{d.control_higher}, both supported {d.both_supported}, neither {d.neither_supported}, "
        f"tied partial {d.tied_partial}"
    )
    left = [row.estimate for row in c.leave_one_out if row.estimate is not None]
    if left:
        lines.append(f"  without one repository: from {_signed(min(left))} to {_signed(max(left))}")
    lines += [
        f"  replays, paired median difference: {c.replays_median_difference:+g} "
        f"{_range(c.replays_interval, '{:+g}')}",
        f"  runner seconds, paired median difference: {c.runner_s_median_difference:+.1f} "
        f"{_range(c.runner_s_interval, '{:+.1f}')}",
    ]
    for arm in c.arms:
        if c.controls:
            lines.append(
                f"  controls, {arm.arm}: a mechanism claimed on {arm.control_claims} of "
                f"{c.controls} (upper bound {arm.control_claims_upper:.3f}), supported on "
                f"{arm.control_supported}"
            )
    for arm in c.arms:
        lines.append(
            f"  per supported mechanism, {arm.arm}: "
            f"{_each(arm.replays_per_success, '{:.1f} replays')}, "
            f"{_each(arm.runner_s_per_success, '{:.1f} runner s')}, "
            f"{_each(_dollars(arm.microusd_per_success), '${:.4f} of API spend')}"
        )
    return lines
