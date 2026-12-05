import copy
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.models import ProbeResult, Verdict
from orderwitness.models.candidate import Candidate
from orderwitness.verifier.keys import generate_key, load_private_key
from orderwitness.verifier.manifest import (
    StaleReason,
    VerdictRejectedError,
    check_verdict,
)
from tests.unit.models.test_candidate import data as candidate_data
from tests.unit.verdicts import candidate, report, signed_json, statement


def test_a_signed_verdict_checks_and_round_trips(keys: tuple[Any, Any]) -> None:
    private, public = keys
    text = signed_json(private, statement(public))
    checked = check_verdict(text, public, candidate=candidate())
    assert checked.statement.verdict is Verdict.MECHANISM_SUPPORTED
    assert json.loads(text)["statement"] == checked.statement.model_dump(mode="json")


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("statement", "verdict"), "order_witness_only"),
        (("statement", "report", "seed"), 8),
        (("statement", "candidate", "handle", "name"), "OTHER_FLAG"),
        (("statement", "verifier", "os_uid"), 0),
        (("statement", "issued_at"), "2026-12-06T09:30:00Z"),
    ],
)
def test_editing_any_signed_field_is_rejected(
    keys: tuple[Any, Any], path: tuple[str, ...], value: Any
) -> None:
    private, public = keys
    document = json.loads(signed_json(private, statement(public)))
    target = document
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(VerdictRejectedError):
        check_verdict(json.dumps(document), public)


def test_a_forged_verdict_signed_by_another_key_is_rejected(
    keys: tuple[Any, Any], tmp_path: Path
) -> None:
    _private, public = keys
    generate_key(tmp_path / "forger")
    forger = load_private_key(tmp_path / "forger")
    claims_real_key = signed_json(forger, statement(public))
    with pytest.raises(VerdictRejectedError, match="signature does not match"):
        check_verdict(claims_real_key, public)
    honest_forger = signed_json(forger, statement(forger.public_key()))
    with pytest.raises(VerdictRejectedError, match="different verifier key"):
        check_verdict(honest_forger, public)


def test_a_verdict_about_another_candidate_is_rejected(keys: tuple[Any, Any]) -> None:
    private, public = keys
    other = copy.deepcopy(candidate_data())
    other["project_tree"] = "d" * 64
    with pytest.raises(VerdictRejectedError, match="different candidate"):
        check_verdict(
            signed_json(private, statement(public)),
            public,
            candidate=Candidate.model_validate_json(json.dumps(other)),
        )


@pytest.mark.parametrize("text", ["not json", "[]", '{"statement": {}}', "{}"])
def test_garbage_is_rejected_not_crashed_on(keys: tuple[Any, Any], text: str) -> None:
    with pytest.raises(VerdictRejectedError):
        check_verdict(text, keys[1])


def test_a_stale_verdict_carries_reasons_and_no_trials(keys: tuple[Any, Any]) -> None:
    private, public = keys
    stale = statement(
        public,
        verdict=Verdict.STALE,
        stale_reasons=(StaleReason.PROJECT_TREE_CHANGED,),
        project_tree_before="e" * 64,
        project_tree_after=None,
        report=None,
    )
    assert check_verdict(signed_json(private, stale), public).statement.verdict is Verdict.STALE
    with pytest.raises(ValidationError, match="at least one reason"):
        statement(public, verdict=Verdict.STALE, report=None)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"verdict": Verdict.ORDER_WITNESS_ONLY}, "does not follow"),
        ({"report": report({"restore": ProbeResult.TARGET_FAIL})}, "does not follow"),
        ({"report": report(image="sha256:" + "f" * 64)}, "candidate's image"),
        ({"report": None}, "trial report"),
        ({"project_tree_after": "e" * 64}, "tree before and after"),
        ({"candidate_digest": "0" * 64}, "candidate_digest"),
        ({"verdict": Verdict.POLICY_DENIED}, "does not issue"),
        ({"stale_reasons": (StaleReason.PROJECT_TREE_CHANGED,)}, "only a stale"),
        ({"issued_at": "yesterday"}, "UTC timestamp"),
    ],
)
def test_inconsistent_statements_cannot_be_built(
    keys: tuple[Any, Any], overrides: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        statement(keys[1], **overrides)


def test_a_report_with_missing_or_extra_trials_is_refused(keys: tuple[Any, Any]) -> None:
    full = report()
    with pytest.raises(ValidationError, match="every scheduled trial"):
        statement(keys[1], report=full.model_copy(update={"trials": full.trials[:-1]}))
    with pytest.raises(ValidationError, match="exactly 3 trials"):
        statement(keys[1], report=full.model_copy(update={"trials_per_arm": 1}))


def test_the_verdict_contains_no_private_key_material(
    keys: tuple[Any, Any], tmp_path: Path
) -> None:
    private, public = keys
    text = signed_json(private, statement(public))
    assert "PRIVATE" not in text
    assert (tmp_path / "k" / "verifier.key").read_text().split("\n")[1] not in text


def test_trials_must_follow_the_schedule_their_seed_determines(keys: tuple[Any, Any]) -> None:
    honest = report(seed=11)
    statement(keys[1], report=honest)
    claimed_other_seed = honest.model_copy(update={"seed": 12})
    with pytest.raises(ValidationError, match="schedule their seed determines"):
        statement(keys[1], report=claimed_other_seed)
    first, second = (
        honest.trials[0],
        next(t for t in honest.trials if t.recipe != honest.trials[0].recipe),
    )
    swapped = tuple(
        t.model_copy(update={"recipe": second.recipe})
        if t.index == first.index
        else t.model_copy(update={"recipe": first.recipe})
        if t.index == second.index
        else t
        for t in honest.trials
    )
    with pytest.raises(ValidationError, match="schedule their seed determines"):
        statement(keys[1], report=honest.model_copy(update={"trials": swapped}))
