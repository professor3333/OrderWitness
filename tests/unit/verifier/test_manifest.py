import copy
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from orderwitness.models import ProbeResult, Verdict
from orderwitness.models.candidate import Candidate
from orderwitness.probe.classify import Observation
from orderwitness.probe.mechanism import EXPECTED, MechanismReport
from orderwitness.probe.witness import Trial
from orderwitness.verifier.keys import PUBLIC_KEY_FILE, generate_key, load_private_key
from orderwitness.verifier.manifest import (
    SignedVerdict,
    StaleReason,
    VerdictRejectedError,
    VerdictStatement,
    VerifierIdentity,
    check_verdict,
)
from orderwitness.verifier.signing import key_id, load_public_key, sign
from tests.unit.models.test_candidate import data as candidate_data

IMAGE = "sha256:" + "c" * 64
TREE = "b" * 64


def candidate() -> Candidate:
    return Candidate.model_validate_json(json.dumps(candidate_data()))


def report(results: dict[Any, ProbeResult] | None = None, image: str = IMAGE) -> MechanismReport:
    c = candidate()
    outcomes = {**EXPECTED, **(results or {})}
    trials = [
        Trial(
            index=index,
            recipe=recipe,
            observation=Observation(result=outcomes[recipe]),
            actual_order=(),
            wall_ms=10,
            image=image,
        )
        for index, recipe in enumerate(r for r in EXPECTED for _ in range(3))
    ]
    return MechanismReport(
        polluter=c.polluter,
        victim=c.incident.victim,
        target=c.incident.signature,
        handle=c.handle,
        seed=7,
        trials_per_arm=3,
        trials=tuple(trials),
    )


@pytest.fixture
def keys(tmp_path: Path) -> tuple[Any, Any]:
    generate_key(tmp_path / "k")
    private = load_private_key(tmp_path / "k")
    public = load_public_key((tmp_path / "k" / PUBLIC_KEY_FILE).read_bytes())
    return private, public


def statement(public: Any, **overrides: Any) -> VerdictStatement:
    c = candidate()
    fields: dict[str, Any] = {
        "schema_version": 1,
        "candidate": c,
        "candidate_digest": c.digest(),
        "verdict": Verdict.MECHANISM_SUPPORTED,
        "project_tree_before": TREE,
        "project_tree_after": TREE,
        "report": report(),
        "verifier": VerifierIdentity(
            key_id=key_id(public), software="orderwitness test", os_user="verifier", os_uid=501
        ),
        "issued_at": "2026-12-05T09:30:00Z",
    }
    fields.update(overrides)
    return VerdictStatement(**fields)


def signed_json(private: Any, s: VerdictStatement) -> str:
    return SignedVerdict(
        statement=s, signature=sign(private, s.model_dump(mode="json"))
    ).model_dump_json()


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
        (("statement", "verifier", "os_user"), "someone-else"),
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
