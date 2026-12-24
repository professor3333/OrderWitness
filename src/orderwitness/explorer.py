"""Build the evidence explorer: a static page and one JSON file, from the committed results.

    uv run python -m orderwitness.explorer --out _site

The page lists every signed verdict, with its signature checked against the published
verifier key while the site is built, every job the job loop ran, the screening ledger and
the clean-machine reproductions. It holds identifiers, outcomes and counts only, as the
results do: no third-party source, no captured value. The page loads nothing from other hosts.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from orderwitness import __version__
from orderwitness.models import Verdict
from orderwitness.models.candidate import Candidate
from orderwitness.verifier.manifest import VerdictRejectedError, check_verdict
from orderwitness.verifier.signing import load_public_key

SCHEMA_VERSION = 1
REPOSITORY = "https://github.com/professor3333/OrderWitness"
EXPECTED = {
    "alone": "pass",
    "pair": "target_fail",
    "restore": "pass",
    "sham": "target_fail",
    "transfer": "target_fail",
}
"""The outcome each arm needs for a supported mechanism; the page counts the trials that gave it."""
PAGE_FILES = ("index.html", "app.js", "style.css", "favicon.svg")
FIGURES = ("arms-light.svg", "arms-dark.svg")
"""The README's figures that the overview shows too, copied from ``docs/assets``."""
RECORD_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})-(.+?)(?:-(\d+))?")
"""A reproduction record's name: its date, where it ran, and the day's number after the first."""


class SiteError(Exception):
    """The results cannot be published as they are."""


def _blob(path: Path, results: Path) -> str:
    """A link to a committed results file on the default branch."""
    return f"{REPOSITORY}/blob/main/results/{path.relative_to(results).as_posix()}"


def verdicts(results: Path) -> list[dict[str, Any]]:
    """Every signed verdict under ``results``, each checked against the published key."""
    public = load_public_key((results / "signed" / "verifier.pub").read_bytes())
    rows = []
    paths = sorted(results.glob("signed/*.verdict.json")) + sorted(
        results.glob("*/signed/*.verdict.json")
    )
    for path in paths:
        candidate_path = path.with_name(path.name.replace(".verdict.json", ".candidate.json"))
        candidate = Candidate.model_validate_json(candidate_path.read_bytes())
        try:
            statement = check_verdict(path.read_text(), public, candidate=candidate).statement
        except VerdictRejectedError as error:
            raise SiteError(f"{path}: the signature does not check: {error}") from error
        parts = path.relative_to(results).parts
        folder = parts[0] if len(parts) == 3 else "signed"
        name = path.name.removesuffix(".verdict.json")
        role = "control" if folder == "signed" and "-control-" in name else "claim"
        arms: Counter[str] = Counter()
        trials = () if statement.report is None else statement.report.trials
        for trial in trials:
            if trial.observation.result.value == EXPECTED[trial.recipe.value]:
                arms[trial.recipe.value] += 1
        incident = statement.candidate.incident
        rows.append(
            {
                "run": folder,
                "name": name,
                "role": role,
                "repository": incident.repository.rstrip("/"),
                "revision": incident.revision,
                "polluter": statement.candidate.polluter,
                "victim": incident.victim,
                "handle": f"{statement.candidate.handle.kind}:{statement.candidate.handle.name}",
                "verdict": statement.verdict.value,
                "arms": {arm: arms[arm] for arm in EXPECTED},
                "trials": len(trials),
                "seed": None if statement.report is None else statement.report.seed,
                "issued_at": statement.issued_at,
                "key_id": statement.verifier.key_id[:16],
                "link": _blob(path, results),
            }
        )
    if not rows:
        raise SiteError(f"no signed verdicts under {results}")
    return rows


def jobs(results: Path, signed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every job of every job-loop run, with its claim, what it paid, and its verdict if signed.

    ``signed`` holds the signed verdicts. A run signs each claim once, so the first of its
    arms to claim that handle carries the verdict.
    """
    waiting = {
        (row["run"], row["name"]): row for row in signed if row["run"].startswith("job-loop")
    }
    rows = []
    for index in sorted(results.glob("job-loop*/jobs.json")):
        run = index.parent.name
        for job in json.loads(index.read_text())["jobs"]:
            report_path = index.parent / job["arm"] / f"{job['incident']}.json"
            report = json.loads(report_path.read_text())
            submission = report.get("submission") or report.get("nomination")
            handle = (submission or {}).get("handle")
            named = None if handle is None else f"{handle['kind']}:{handle['name']}"
            verdict = waiting.get((run, job["incident"]))
            if verdict is not None and named == verdict["handle"]:
                del waiting[run, job["incident"]]
            else:
                verdict = None
            rows.append(
                {
                    "run": run,
                    "arm": job["arm"],
                    "incident": job["incident"],
                    "claim": None if submission is None else submission["claim_level"],
                    "handle": named,
                    "end": report["end"],
                    "stop": report["stop"],
                    "signed": None if verdict is None else verdict["verdict"],
                    "replays": report["probes_paid"],
                    "decisions": report["spent"]["decisions"],
                    "wall_s": job["wall_s"],
                    "link": _blob(report_path, results),
                }
            )
    if waiting:
        raise SiteError(f"signed verdicts that no job claimed: {sorted(waiting)}")
    return rows


def screening(results: Path) -> list[dict[str, Any]]:
    """The screening ledger: one outcome per screened position, in order."""
    rows = []
    for line in (results / "screening" / "records.jsonl").read_text().splitlines():
        record = json.loads(line)
        rows.append(
            {
                "position": record["position"],
                "repository": record["url"].rstrip("/"),
                "revision": record["revision"],
                "status": record["status"],
                "reason": record["reason"],
                **({"duplicate_of": record["duplicate_of"]} if "duplicate_of" in record else {}),
            }
        )
    return sorted(rows, key=lambda row: row["position"])


def record_order(name: str) -> tuple[str, int, str]:
    """Where a reproduction record falls in time: by date, then by the day's number.

    A day's first record has no number, so sorting the names alone would put it after the third.
    """
    match = RECORD_NAME.fullmatch(name)
    if match is None:
        raise SiteError(f"reproduction record {name!r} is not named DATE-WHERE[-N]")
    return match[1], int(match[3] or 1), match[2]


def reproductions(results: Path) -> list[dict[str, Any]]:
    """Every published replay of the bundles, on a clean runner or this machine, oldest first."""
    rows = []
    paths = sorted(
        (results / "reproduction").glob("*.json"), key=lambda path: record_order(path.stem)
    )
    for path in paths:
        record = json.loads(path.read_text())
        hosted = record.get("hosted_run") or {}
        rows.append(
            {
                "record": path.stem,
                "where": "GitHub-hosted runner" if hosted else "development machine",
                "reproduced": record["reproduced"],
                "bundles": len(record["bundles"]),
                "commit": hosted.get("commit"),
                "run": hosted.get("run"),
                "link": _blob(path, results),
            }
        )
    return rows


def build(
    results: Path, page: Path, out: Path, *, commit: str | None, figures: Path
) -> dict[str, Any]:
    """Write the page, its figures and its data to ``out``; return the data's summary."""
    signed = verdicts(results)
    job_rows = jobs(results, signed)
    screened = screening(results)
    replays = reproductions(results)
    data = {
        "schema_version": SCHEMA_VERSION,
        "commit": commit,
        "orderwitness": __version__,
        "verdicts": signed,
        "jobs": job_rows,
        "screening": screened,
        "reproductions": replays,
    }
    meta = {
        "commit": commit,
        "verdicts": len(signed),
        "supported": sum(row["verdict"] == Verdict.MECHANISM_SUPPORTED.value for row in signed),
        "jobs": len(job_rows),
        "screened": sum(row["status"] != "duplicate" for row in screened),
        "reproductions": len(replays),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "data").mkdir(exist_ok=True)
    (out / "data" / "evidence.json").write_text(json.dumps(data, indent=1) + "\n")
    (out / "data" / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    for name in PAGE_FILES:
        shutil.copyfile(page / name, out / name)
    for name in FIGURES:
        shutil.copyfile(figures / name, out / name)
    return meta


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m orderwitness.explorer", description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--page", type=Path, default=Path("site"), help="the page's own files")
    parser.add_argument(
        "--figures", type=Path, default=Path("docs/assets"), help="where the README's figures are"
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--commit", help="the commit the results come from, shown on the page")
    args = parser.parse_args(argv)
    try:
        meta = build(args.results, args.page, args.out, commit=args.commit, figures=args.figures)
    except (SiteError, OSError, ValueError) as error:
        print(f"site: {error}", file=sys.stderr)
        return 1
    print(json.dumps(meta))
    return 0


if __name__ == "__main__":
    sys.exit(main())
