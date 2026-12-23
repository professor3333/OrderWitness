"""Build a table of outcomes from a published job-loop run, for ow compare (ADR 0049).

usage: python build.py RUN_DIR ARM... --out FILE

Every job of the named arms becomes one row (seed 0, kind positive: the run's incidents are
development positives). A mechanism claim takes the verdict of a published signed verdict whose
candidate is exactly the job's: repository, revision, polluter, victim, handle, image and source
tree. A mechanism claim with no such verdict, or with verdicts that disagree, stops the build.
Replays are the executions the job was charged; runner seconds are the replays' own durations
from the job's steps, so a model's thinking time is not in them.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from orderwitness.evaluation.paired import Claim, Kind, Outcome, Outcomes
from orderwitness.models.candidate import Candidate
from orderwitness.models.enums import Verdict
from orderwitness.verifier.manifest import check_verdict
from orderwitness.verifier.signing import load_public_key

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "results"
DURATION = re.compile(r"\((\d+) ms\)$")


def signed() -> dict[tuple[str, ...], list[tuple[Verdict, str]]]:
    public = load_public_key((RESULTS / "signed" / "verifier.pub").read_bytes())
    found: dict[tuple[str, ...], list[tuple[Verdict, str]]] = {}
    paths = sorted(RESULTS.glob("signed/*.verdict.json")) + sorted(
        RESULTS.glob("*/signed/*.verdict.json")
    )
    for path in paths:
        name = path.name.replace(".verdict.json", ".candidate.json")
        candidate = Candidate.model_validate_json(path.with_name(name).read_bytes())
        statement = check_verdict(path.read_text(), public, candidate=candidate).statement
        incident = statement.candidate.incident
        key = (
            incident.repository.rstrip("/"),
            incident.revision,
            candidate.polluter,
            incident.victim,
            f"{candidate.handle.kind}:{candidate.handle.name}",
            candidate.image,
            candidate.project_tree,
        )
        found.setdefault(key, []).append((statement.verdict, str(path.relative_to(ROOT))))
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("arms", nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    verdicts = signed()
    rows = []
    for job in json.loads((args.run / "jobs.json").read_text())["jobs"]:
        if job["arm"] not in args.arms:
            continue
        report = json.loads((args.run / job["arm"] / f"{job['incident']}.json").read_text())
        manifest = json.loads((ROOT / "benchmark/public" / f"{job['incident']}.json").read_text())
        submission = report["submission"]
        verdict, evidence = None, None
        if submission is None:
            claim = Claim.NONE
        elif submission["claim_level"] == "order_witness":
            claim = Claim.ORDER_WITNESS
        else:
            claim = Claim.MECHANISM
            handle = submission["handle"]
            key = (
                manifest["repository"].rstrip("/"),
                manifest["revision"],
                submission["polluter"],
                submission["victim"],
                f"{handle['kind']}:{handle['name']}",
                job["image"],
                job["source_tree"],
            )
            matches = verdicts.get(key)
            if not matches or len({v for v, _ in matches}) != 1:
                print(
                    f"{job['incident']} {job['arm']}: no single verdict for {key}", file=sys.stderr
                )
                return 1
            verdict, evidence = matches[0]
        milliseconds = [int(m.group(1)) for step in report["steps"] if (m := DURATION.search(step))]
        rows.append(
            Outcome(
                incident=job["incident"],
                repository=manifest["repository"].rstrip("/"),
                kind=Kind.POSITIVE,
                arm=job["arm"],
                seed=0,
                claim=claim,
                verdict=verdict,
                replays=report["spent"]["executions"],
                runner_s=sum(milliseconds) / 1000,
                decisions=report["spent"]["decisions"],
                api_microusd=report["spent"]["api_microusd"],
                evidence=evidence,
            )
        )
    rows.sort(key=lambda row: (row.incident, row.arm))
    table = Outcomes(schema_version=1, outcomes=tuple(rows))
    args.out.write_text(table.model_dump_json(indent=2) + "\n")
    print(f"{len(rows)} rows from {args.run.name} into {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
