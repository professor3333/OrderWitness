import math
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.evaluation.paired import (
    Claim,
    Comparison,
    ComparisonError,
    Decision,
    Interval,
    Kind,
    Outcome,
    Outcomes,
    binomial_upper,
    compare,
    decide,
    percentile_interval,
    render,
)
from orderwitness.models.enums import Verdict

SUPPORTED, REFUSED, WITNESS, NOTHING = "supported", "refused", "witness", "nothing"
ENDS = {
    SUPPORTED: (Claim.MECHANISM, Verdict.MECHANISM_SUPPORTED),
    REFUSED: (Claim.MECHANISM, Verdict.ORDER_WITNESS_ONLY),
    WITNESS: (Claim.ORDER_WITNESS, None),
    NOTHING: (Claim.NONE, None),
}


def row(
    incident: str,
    arm: str,
    end: str,
    *,
    repository: str | None = None,
    seed: int = 0,
    kind: Kind = Kind.POSITIVE,
    replays: int = 5,
    runner_s: float = 4.0,
    api_microusd: int = 0,
) -> Outcome:
    claim, verdict = ENDS[end]
    return Outcome(
        incident=incident,
        repository=repository or f"https://example.invalid/{incident}",
        kind=kind,
        arm=arm,
        seed=seed,
        claim=claim,
        verdict=verdict,
        replays=replays,
        runner_s=runner_s,
        decisions=0,
        api_microusd=api_microusd,
    )


def pairs(*ends: tuple[str, str]) -> list[Outcome]:
    """One incident per repository, the treatment's end then the control's."""
    rows = []
    for number, (treated, controlled) in enumerate(ends):
        rows += [row(f"i{number}", "t", treated), row(f"i{number}", "c", controlled)]
    return rows


def run(
    outcomes: list[Outcome],
    *,
    control: str = "c",
    margin: float = 0.1,
    resamples: int = 2000,
    confidence: float = 0.95,
) -> Comparison:
    return compare(
        outcomes,
        treatment="t",
        control=control,
        margin=margin,
        seed=7,
        resamples=resamples,
        confidence=confidence,
    )


def test_zero_false_claims_in_twelve_controls_still_allows_about_22_percent() -> None:
    assert binomial_upper(0, 12) == pytest.approx(1 - 0.05 ** (1 / 12), abs=1e-9)
    assert binomial_upper(0, 12) == pytest.approx(0.2209, abs=1e-4)


def test_the_upper_bound_leaves_the_declared_tail_below_it() -> None:
    upper = binomial_upper(3, 20)
    tail = sum(math.comb(20, i) * upper**i * (1 - upper) ** (20 - i) for i in range(4))
    assert tail == pytest.approx(0.05, abs=1e-9)
    assert binomial_upper(20, 20) == 1.0
    with pytest.raises(ComparisonError):
        binomial_upper(3, 2)


def test_the_interval_is_taken_at_the_positions_the_adr_fixes() -> None:
    assert percentile_interval(range(10_000)) == Interval(lower=250, upper=9749)
    assert percentile_interval(range(40)) == Interval(lower=1, upper=38)
    assert percentile_interval([0.5]) == Interval(lower=0.5, upper=0.5)


@pytest.mark.parametrize(
    ("lower", "upper", "decision"),
    [
        (0.05, 0.3, Decision.BENEFIT),
        (0.01, 0.05, Decision.BENEFIT_BELOW_MARGIN),
        (-0.05, 0.05, Decision.NO_WORTHWHILE_BENEFIT),
        (0.0, 0.0, Decision.NO_WORTHWHILE_BENEFIT),
        (-0.05, 0.3, Decision.INCONCLUSIVE),
        (0.0, 0.1, Decision.INCONCLUSIVE),
    ],
)
def test_the_decision_follows_the_interval_and_the_margin(
    lower: float, upper: float, decision: Decision
) -> None:
    assert decide(Interval(lower=lower, upper=upper), margin=0.1) is decision


def test_arms_that_agree_everywhere_show_no_worthwhile_benefit() -> None:
    result = run(pairs((SUPPORTED, SUPPORTED), (WITNESS, WITNESS), (REFUSED, REFUSED)))
    assert result.difference == 0
    assert result.interval == Interval(lower=0, upper=0)
    assert result.decision is Decision.NO_WORTHWHILE_BENEFIT
    d = result.discordant
    assert (d.treatment_higher, d.control_higher, d.both_supported, d.neither_supported) == (
        0,
        0,
        1,
        2,
    )
    assert [arm.rate for arm in result.arms] == [pytest.approx(1 / 3)] * 2
    assert [arm.refused for arm in result.arms] == [1, 1]


def test_a_benefit_on_most_repositories_is_found_and_the_draw_is_reproducible() -> None:
    outcomes = pairs(*[(SUPPORTED, WITNESS)] * 9, (WITNESS, WITNESS), (SUPPORTED, SUPPORTED))
    first = run(outcomes)
    assert first.difference == pytest.approx(9 / 11)
    assert first.interval.lower > 0
    assert first.decision is Decision.BENEFIT
    assert first.discordant.treatment_higher == 9
    assert run(outcomes) == first
    assert [row.repository for row in first.leave_one_out] == sorted(
        row.repository for row in first.leave_one_out
    )


def test_the_bootstrap_draws_repositories_not_incidents() -> None:
    """Four incidents from one repository: every resample draws all of them, so no spread."""
    repository = "https://example.invalid/one"
    outcomes = []
    for number, (treated, controlled) in enumerate(
        [(SUPPORTED, WITNESS), (WITNESS, WITNESS), (WITNESS, WITNESS), (WITNESS, WITNESS)]
    ):
        outcomes += [
            row(f"i{number}", "t", treated, repository=repository),
            row(f"i{number}", "c", controlled, repository=repository),
        ]
    result = run(outcomes)
    assert result.positives == 4
    assert result.repositories == 1
    assert result.interval == Interval(lower=0.25, upper=0.25)
    assert result.leave_one_out[0].estimate is None
    assert result.by_repository[0].incidents == 4


def test_leaving_a_repository_out_drops_all_its_incidents() -> None:
    big, small = "https://example.invalid/big", "https://example.invalid/small"
    outcomes = [
        *(row(f"b{n}", "t", SUPPORTED, repository=big) for n in range(3)),
        *(row(f"b{n}", "c", WITNESS, repository=big) for n in range(3)),
        row("s", "t", WITNESS, repository=small),
        row("s", "c", WITNESS, repository=small),
    ]
    result = run(outcomes)
    assert result.difference == pytest.approx(3 / 4)
    without = {row.repository: row.estimate for row in result.leave_one_out}
    assert without == {big: 0.0, small: 1.0}


def test_seeds_are_averaged_within_an_incident() -> None:
    outcomes = [
        row("i0", "t", SUPPORTED, seed=0),
        row("i0", "t", SUPPORTED, seed=1),
        row("i0", "t", WITNESS, seed=2),
        row("i0", "c", SUPPORTED),
        row("i1", "t", SUPPORTED, seed=0),
        row("i1", "t", WITNESS, seed=1),
        row("i1", "c", SUPPORTED, seed=0),
        row("i1", "c", WITNESS, seed=1),
    ]
    result = run(outcomes)
    assert result.positives == 2
    assert result.arms[0].supported == pytest.approx(2 / 3 + 1 / 2)
    assert result.arms[0].attempts == 5
    assert result.discordant.control_higher == 1
    assert result.discordant.tied_partial == 1
    assert result.difference == pytest.approx((2 / 3 - 1) / 2)


def test_paired_medians_of_replays_and_seconds() -> None:
    outcomes = [
        row("i0", "t", SUPPORTED, replays=3, runner_s=2.0),
        row("i0", "c", SUPPORTED, replays=5, runner_s=3.0),
        row("i1", "t", WITNESS, replays=4, runner_s=6.0),
        row("i1", "c", WITNESS, replays=8, runner_s=4.0),
        row("i2", "t", WITNESS, replays=9, runner_s=9.0),
        row("i2", "c", WITNESS, replays=9, runner_s=9.5),
    ]
    result = run(outcomes)
    assert result.replays_median_difference == -2
    assert result.runner_s_median_difference == pytest.approx(-0.5)
    assert result.replays_interval.lower <= -2 <= result.replays_interval.upper


def test_controls_count_false_claims_with_their_bound_and_leave_the_endpoint_alone() -> None:
    outcomes = pairs((SUPPORTED, SUPPORTED))
    for number in range(12):
        treated = REFUSED if number == 0 else NOTHING
        outcomes += [
            row(f"k{number}", "t", treated, kind=Kind.CONTROL),
            row(f"k{number}", "c", NOTHING, kind=Kind.CONTROL),
        ]
    result = run(outcomes)
    assert (result.positives, result.controls) == (1, 12)
    treatment, control = result.arms
    assert (treatment.control_claims, treatment.control_supported) == (1, 0)
    assert treatment.control_claims_upper == pytest.approx(binomial_upper(1, 12))
    assert control.control_claims == 0
    assert control.control_claims_upper == pytest.approx(0.2209, abs=1e-4)
    assert result.difference == 0
    assert treatment.attempts == 1


def test_cost_per_success_is_undefined_when_nothing_is_supported() -> None:
    result = run(pairs((WITNESS, SUPPORTED)), resamples=10)
    treatment, control = result.arms
    assert treatment.replays_per_success is None
    assert treatment.runner_s_per_success is None
    assert control.replays_per_success == 5
    text = "\n".join(render(result))
    assert "per supported mechanism, t: undefined, undefined, undefined" in text
    assert "per supported mechanism, c: 5.0 replays, 4.0 runner s, $0.0000 of API spend" in text


def test_other_arms_in_the_table_are_left_alone() -> None:
    outcomes = [*pairs((SUPPORTED, WITNESS)), row("i0", "other", NOTHING)]
    assert run(outcomes).arms[0].attempts == 1


@pytest.mark.parametrize(
    ("outcomes", "message"),
    [
        ([row("i0", "t", SUPPORTED)], "i0 has no outcome for c"),
        (
            [row("i0", "t", SUPPORTED), row("i0", "t", WITNESS), row("i0", "c", WITNESS)],
            "repeats seed 0",
        ),
        (
            [row("i0", "t", SUPPORTED), row("i0", "c", WITNESS, repository="https://x.invalid")],
            "more than one repository",
        ),
        (
            [
                row("i0", "t", NOTHING, kind=Kind.CONTROL),
                row("i0", "c", NOTHING, kind=Kind.CONTROL),
            ],
            "no positive incidents",
        ),
    ],
)
def test_an_incomplete_table_is_refused(outcomes: list[Outcome], message: str) -> None:
    with pytest.raises(ComparisonError, match=message):
        run(outcomes)


@pytest.mark.parametrize(
    ("setting", "message"),
    [
        ({"control": "t"}, "different arms"),
        ({"margin": 0.0}, "margin"),
        ({"confidence": 1.0}, "confidence"),
        ({"resamples": 0}, "resample"),
    ],
)
def test_settings_out_of_range_are_refused(setting: dict[str, Any], message: str) -> None:
    with pytest.raises(ComparisonError, match=message):
        run(pairs((SUPPORTED, WITNESS)), **setting)


def test_only_a_mechanism_claim_can_be_supported() -> None:
    with pytest.raises(ValidationError, match="only a mechanism claim"):
        Outcome(
            incident="i0",
            repository="https://example.invalid/i0",
            kind=Kind.POSITIVE,
            arm="t",
            seed=0,
            claim=Claim.ORDER_WITNESS,
            verdict=Verdict.MECHANISM_SUPPORTED,
            replays=1,
            runner_s=1.0,
            decisions=0,
            api_microusd=0,
        )


def test_a_table_reads_from_json() -> None:
    table = Outcomes(schema_version=1, outcomes=tuple(pairs((SUPPORTED, WITNESS))))
    again = Outcomes.model_validate_json(table.model_dump_json())
    assert again == table
    assert run(list(again.outcomes)).difference == 1


def test_the_report_reads_as_lines() -> None:
    text = "\n".join(render(run(pairs((SUPPORTED, WITNESS), (WITNESS, WITNESS)))))
    assert (
        "paired comparison: t against c, on 2 positives from 2 repositories and 0 controls" in text
    )
    assert "difference +0.500, 95% interval" in text
    assert "over 2000 resamples of repositories (seed 7)" in text
    assert "incidents: t higher 1, c higher 0, both supported 0, neither 1, tied partial 0" in text
    assert "without one repository: from +0.000 to +1.000" in text
