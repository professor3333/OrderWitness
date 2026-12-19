"""The locked evaluation set is the one ADR 0023's rule gives, and no policy has run on it yet."""

import json
from pathlib import Path
from typing import Any

import pytest

from orderwitness.curation.controls import ControlKind, ControlReport
from orderwitness.curation.locked import CONTROLS_PER_KIND, Label, LockedSet, problems
from orderwitness.curation.screening import ScreeningStatus, read_records
from orderwitness.models.incident import IncidentManifest
from orderwitness.sandbox.container import DEFAULT_TIMEOUT_S

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "results" / "locked-set"
LOCKED = LockedSet.model_validate_json((REPO / "benchmark" / "locked" / "v1.json").read_bytes())
RECORDS = {r.position: r for r in read_records(REPO / "results" / "screening" / "records.jsonl")}
CANDIDATES: list[dict[str, Any]] = [
    json.loads(line) for line in (RESULTS / "candidates.jsonl").read_text().splitlines()
]
SCIKIT_HEP = 1
"""Left out of the candidates: it has a development incident from a later analysis."""
DRAWN_FROM = {
    ControlKind.ORDER_PASSES: {ScreeningStatus.NOT_CONFIRMED},
    ControlKind.FAILS_ALONE: {ScreeningStatus.VICTIM_FAILS_ALONE, ScreeningStatus.INVALID_RUN},
    ControlKind.OTHER_SIGNATURE: {ScreeningStatus.NOT_CONFIRMED},
}


def _project(url: str) -> str:
    return url.rstrip("/").lower()


def test_nothing_in_the_locked_set_has_changed() -> None:
    assert list(problems(LOCKED, REPO)) == []


def test_the_positives_are_every_unread_held_out_incident() -> None:
    """Screening batches 8 to 13, from position 70, without Verifone, whose tests were read."""
    held_out = [
        _project(r.url)
        for position, r in sorted(RECORDS.items())
        if 70 <= position < 130 and r.status is ScreeningStatus.REPRODUCED
    ]
    assert len(held_out) == 25
    held_out.remove("https://github.com/vilkasgroup/verifone")
    assert [_project(i.repository) for i in LOCKED.incidents if i.label is Label.POSITIVE] == (
        held_out
    )


def test_the_controls_are_the_first_candidates_in_ledger_order_that_qualified() -> None:
    used: set[int] = set()
    for kind in ControlKind:
        tried = [c for c in CANDIDATES if c["kind"] == kind]
        qualified = [c["position"] for c in tried if c["outcome"] == "qualified"]
        eligible = [
            position
            for position, record in sorted(RECORDS.items())
            if record.status in DRAWN_FROM[kind] and position not in {SCIKIT_HEP, *used}
        ]
        assert [c["position"] for c in tried] == eligible[: len(tried)]
        assert len(qualified) == CONTROLS_PER_KIND
        assert tried[-1]["outcome"] == "qualified"
        assert all(c["repository"] == RECORDS[c["position"]].url.rstrip("/") for c in tried)
        locked = [i.incident for i in LOCKED.incidents if i.control is kind]
        assert locked == [
            f"locked/controls/{c['control']}.json" for c in tried if c["control"] is not None
        ]
        used.update(qualified)


@pytest.mark.parametrize(
    "candidate", [c for c in CANDIDATES if c["attempt"]], ids=lambda c: c["attempt"]
)
def test_every_candidate_was_judged_by_its_replays(candidate: dict[str, Any]) -> None:
    report = ControlReport.model_validate_json(
        (RESULTS / "attempts" / candidate["attempt"]).read_bytes()
    )
    assert report.kind == candidate["kind"]
    assert report.confirmation.victim == candidate["victim"]
    assert report.qualified is (candidate["outcome"] == "qualified")
    assert report.confirmation.trials[0].image == RECORDS[candidate["position"]].image


def test_a_candidate_without_replays_was_never_built() -> None:
    unbuilt = [c for c in CANDIDATES if not c["attempt"]]
    assert all(c["outcome"] in {"not_qualified", "passed_over"} and c["reason"] for c in unbuilt)
    assert {c["attempt"] for c in CANDIDATES if c["attempt"]} == {
        p.name for p in (RESULTS / "attempts").iterdir()
    }


@pytest.mark.parametrize(
    "entry", [i for i in LOCKED.incidents if i.control], ids=lambda i: Path(i.incident).stem
)
def test_every_control_holds_on_the_image_its_recipe_builds(entry: Any) -> None:
    manifest = IncidentManifest.model_validate_json(
        (REPO / "benchmark" / entry.incident).read_bytes()
    )
    report = ControlReport.model_validate_json(
        (RESULTS / "replays" / Path(entry.incident).name).read_bytes()
    )
    assert report.qualified
    assert not report.confirmation.confirmed
    assert report.kind is entry.control
    assert report.confirmation.incident_digest == entry.digest
    assert report.confirmation.order == manifest.order
    assert len({t.image for t in report.confirmation.trials}) == 1
    assert all(t.wall_ms < DEFAULT_TIMEOUT_S * 1000 for t in report.confirmation.trials)


def test_no_policy_has_run_on_the_locked_set() -> None:
    """A run on it needs a declaration first. That change replaces this test."""
    locked = {Path(i.incident).stem for i in LOCKED.incidents}
    seen = {
        job["incident"]
        for path in (REPO / "results").glob("*/jobs.json")
        for job in json.loads(path.read_text())["jobs"]
    }
    searched = {p.name.split(".ddmin")[0] for p in (REPO / "results").glob("search*/*.ddmin.json")}
    assert len(seen) >= 32
    assert len(searched) >= 32
    assert locked.isdisjoint(seen | searched)
