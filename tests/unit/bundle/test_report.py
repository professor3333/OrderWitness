from orderwitness.bundle.report import render_report
from orderwitness.models import ProbeResult, Verdict
from orderwitness.probe.classify import InvalidReason, Observation
from orderwitness.verifier.manifest import StaleReason
from tests.unit.verdicts import Keys, candidate, report, signed, statement


def test_a_supported_mechanism_report_shows_claim_evidence_and_commands(keys: Keys) -> None:
    text = render_report(signed(keys[0], statement(keys[1])), bundle_name="parse_it")
    c = candidate()
    assert text.startswith("# OrderWitness evidence report\n")
    assert "**Verdict: mechanism supported.**" in text
    assert f"| Polluter | `{c.polluter}` |" in text
    assert "| restore | polluter, restore the handle before the victim | `pass` | 3/3 |" in text
    assert "None: every trial gave its arm's expected result." in text
    assert "ow replay parse_it/manifest.json" in text
    assert "ow review parse_it --decision accepted" in text
    assert "not a guarantee about any fix" in text


def test_order_witness_only_lists_every_dissenting_trial_and_leaves_the_cause_empty(
    keys: Keys,
) -> None:
    failed = report({"restore": ProbeResult.TARGET_FAIL, "transfer": ProbeResult.PASS})
    s = statement(keys[1], verdict=Verdict.ORDER_WITNESS_ONLY, report=failed)
    text = render_report(signed(keys[0], s))
    assert "**the cause is left empty**" in text
    assert (
        "| restore | polluter, restore the handle before the victim | `pass` | "
        "0/3 (other: target_fail) |" in text
    )
    dissent = [line for line in text.splitlines() if line.startswith("- Trial ")]
    assert len(dissent) == 6
    assert all("expected" in line for line in dissent)


def test_invalid_trials_show_their_reason(keys: Keys) -> None:
    base = report()
    first_sham = next(t for t in base.trials if t.recipe.value == "sham")
    invalid = Observation(result=ProbeResult.INVALID, reason=InvalidReason.SHAM_NOT_INERT)
    trials = tuple(
        t.model_copy(update={"observation": invalid}) if t.index == first_sham.index else t
        for t in base.trials
    )
    s = statement(
        keys[1],
        verdict=Verdict.ORDER_WITNESS_ONLY,
        report=base.model_copy(update={"trials": trials}),
    )
    text = render_report(signed(keys[0], s))
    assert (
        f"- Trial {first_sham.index} · sham: `invalid` "
        "(expected `target_fail`, reason `sham_not_inert`)" in text
    )


def test_a_stale_report_has_no_evidence_and_no_replay(keys: Keys) -> None:
    s = statement(
        keys[1],
        verdict=Verdict.STALE,
        stale_reasons=(StaleReason.PROJECT_TREE_CHANGED,),
        project_tree_after=None,
        report=None,
    )
    text = render_report(signed(keys[0], s))
    assert "## Evidence" not in text
    assert "ow replay" not in text
    assert "- Stale: project tree changed." in text


def test_rendering_is_deterministic_and_carries_no_values(keys: Keys) -> None:
    v = signed(keys[0], statement(keys[1]))
    assert render_report(v) == render_report(v)
    assert render_report(v).endswith("```\n")
