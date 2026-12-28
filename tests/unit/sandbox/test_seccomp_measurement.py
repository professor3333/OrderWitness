"""ADR 0046's measurement: the benchmark confirmed again under the guests' profile, as published."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from orderwitness.sandbox import seccomp

REPO = Path(__file__).resolve().parents[3]
RESULTS = REPO / "results" / "guest-seccomp"
RECORD: dict[str, Any] = json.loads((RESULTS / "confirmations.json").read_text())
EXPECTED = {"alone": "pass", "prefix": "target_fail"}


def short(run: dict[str, Any]) -> list[tuple[str, str, str | None]]:
    """The trials of one confirmation that did not give their arm's expected outcome."""
    return [
        (t["arm"], t["result"], t["reason"])
        for t in run["trials"]
        if t["result"] != EXPECTED[t["arm"]]
    ]


def test_the_record_covers_every_benchmark_incident_under_the_shipped_profile() -> None:
    incidents = {path.stem for path in (REPO / "benchmark" / "public").glob("*.json")}
    assert {run["incident"] for run in RECORD["full_run"]} == incidents
    assert RECORD["incidents"] == len(incidents) == 76
    assert RECORD["profile_sha256"] == hashlib.sha256(seccomp.PROFILE.read_bytes()).hexdigest()
    assert all(len(run["trials"]) == 6 and run["seed"] == 301 for run in RECORD["full_run"])


def test_72_were_confirmed_at_once_and_the_rest_fell_short_only_by_time_under_load() -> None:
    unconfirmed = {
        run["incident"]: short(run) for run in RECORD["full_run"] if not run["confirmed"]
    }
    assert RECORD["confirmed"] == 72
    assert unconfirmed == {
        "HARK-simulated-values": [("prefix", "invalid", "timed_out")] * 2,
        "impedance.py-each-element": [("prefix", "invalid", "timed_out")],
        "plcx-clientx": [("prefix", "pass", None)],
        "sporco-plot": [("prefix", "invalid", "timed_out")] * 3,
    }
    assert all(not short(run) for run in RECORD["full_run"] if run["confirmed"])
    trials = Counter(t["result"] for run in RECORD["full_run"] for t in run["trials"])
    assert trials == Counter({"pass": 229, "target_fail": 221, "invalid": 6})


def test_each_of_the_four_was_confirmed_alone_under_the_profile() -> None:
    rechecked = {run["incident"]: run for run in RECORD["rechecks"]["new"]}
    unconfirmed = {run["incident"] for run in RECORD["full_run"] if not run["confirmed"]}
    assert set(rechecked) == unconfirmed
    assert all(run["confirmed"] and not short(run) for run in rechecked.values())
    assert all(run["load_at_start"] < 8 for run in rechecked.values())


def test_the_engine_default_control_lost_one_trial_to_time_as_well() -> None:
    control = {run["incident"]: short(run) for run in RECORD["rechecks"]["default"]}
    assert control == {
        "HARK-simulated-values": [],
        "impedance.py-each-element": [("alone", "invalid", "timed_out")],
        "plcx-clientx": [],
        "sporco-plot": [],
    }


def test_every_published_bundle_reproduced_under_the_profile_here_and_on_a_hosted_runner() -> None:
    bundles = {path.parent.name for path in (REPO / "results" / "bundles").glob("*/manifest.json")}
    # The measurement covers the sixteen bundles of its day; later bundles are not in it.
    for name, system in (
        ("hosted-reproduction.json", "Linux"),
        ("local-reproduction.json", "Darwin"),
    ):
        run = json.loads((RESULTS / name).read_text())
        assert run["machine"]["system"] == system
        assert run["reproduced"] == len(run["bundles"]) == 16
        assert {bundle["bundle"] for bundle in run["bundles"]} <= bundles
        assert all(bundle["status"] == "reproduced" for bundle in run["bundles"])
    hosted = json.loads((RESULTS / "hosted-reproduction.json").read_text())["hosted_run"]
    assert hosted["commit"].startswith(RECORD["run_commit"])


def test_every_locked_control_keeps_its_kind_under_the_profile() -> None:
    locked = json.loads((REPO / "benchmark" / "locked" / "v1.json").read_text())["incidents"]
    kinds = {entry["recipe"]: entry["control"] for entry in locked if entry["label"] == "control"}
    controls = {control["recipe"]: control for control in RECORD["controls"]}
    assert {name: control["kind"] for name, control in controls.items()} == kinds
    redrawn = {name for name, control in controls.items() if not control["same_incident"]}
    assert redrawn == {"pyTrnsysType"}
    redraft = REPO / "results" / "locked-set" / "redraft" / "pyTrnsysType.incident.json"
    assert (
        controls["pyTrnsysType"]["drawn_sha256"] == hashlib.sha256(redraft.read_bytes()).hexdigest()
    )
    for name in kinds:
        if name not in redrawn:
            published = REPO / "benchmark" / controls[name]["incident"]
            assert (
                controls[name]["drawn_sha256"] == hashlib.sha256(published.read_bytes()).hexdigest()
            )
    assert all(controls[name]["exit"] == 0 for name in kinds if name not in redrawn)
    replayed = RECORD["pyTrnsysType_published_control"]
    assert replayed["incident"] == "locked/controls/pyTrnsysType-derivative.json"
    for arm in ("new", "default"):
        assert [trial["result"] for trial in replayed[arm]] == ["pass"] * 6
