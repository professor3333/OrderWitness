"""Command-line entry point for the ``ow`` tool."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from orderwitness import __version__
from orderwitness.models.incident import IncidentManifest
from orderwitness.probe.witness import TRIALS_PER_ARM, Recipe, WitnessReport, check_order_witness
from orderwitness.sandbox import LocalRunner

EXIT_ESTABLISHED = 0
EXIT_NOT_ESTABLISHED = 1
EXIT_USAGE = 2

_UNSANDBOXED_REFUSAL = (
    "ow witness: only the unsandboxed local runner exists so far. It runs the project's tests "
    "with your user, files and network. Pass --unsandboxed-local to confirm the project is "
    "trusted."
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ow",
        description=(
            "Explain an order-dependent pytest failure: find the earlier test that "
            "changed shared state and verify the mechanism with controlled replays."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    _add_witness_parser(commands)
    return parser


def _add_witness_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    witness = commands.add_parser(
        "witness",
        help="check whether a polluter reproducibly breaks the incident's victim",
        description=(
            "Run the victim alone and after the polluter, in fresh processes, "
            f"{TRIALS_PER_ARM} trials each in a seeded order. Exit status 0 means the order "
            "witness is established, 1 means it is not, 2 means the input was rejected."
        ),
    )
    witness.add_argument("--project", type=Path, required=True, help="project root to replay")
    witness.add_argument("--incident", type=Path, required=True, help="incident manifest (JSON)")
    witness.add_argument("--polluter", required=True, help="node ID of the suspected polluter")
    witness.add_argument(
        "--python", type=Path, required=True, help="the project's interpreter, with pytest"
    )
    witness.add_argument("--seed", type=int, default=301, help="schedule seed (default: 301)")
    witness.add_argument("--trials", type=int, default=TRIALS_PER_ARM, help=argparse.SUPPRESS)
    witness.add_argument("--json", type=Path, help="also write the full report to this file")
    witness.add_argument(
        "--unsandboxed-local",
        action="store_true",
        help="confirm the project is trusted: tests run without isolation",
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "witness":
        return _run_witness(args)
    parser.print_help()
    return 0


def _run_witness(args: argparse.Namespace) -> int:
    if not args.unsandboxed_local:
        print(_UNSANDBOXED_REFUSAL, file=sys.stderr)
        return EXIT_USAGE
    try:
        manifest = IncidentManifest.model_validate_json(args.incident.read_bytes())
    except OSError as error:
        print(f"ow witness: cannot read incident: {error}", file=sys.stderr)
        return EXIT_USAGE
    except ValidationError as error:
        print(f"ow witness: invalid incident manifest:\n{error}", file=sys.stderr)
        return EXIT_USAGE
    if args.polluter not in manifest.predecessors:
        print("ow witness: --polluter must be a predecessor of the victim", file=sys.stderr)
        return EXIT_USAGE
    if not args.project.is_dir():
        print(f"ow witness: project directory not found: {args.project}", file=sys.stderr)
        return EXIT_USAGE
    if not (args.python.is_file() and os.access(args.python, os.X_OK)):
        print(
            f"ow witness: interpreter not found or not executable: {args.python}", file=sys.stderr
        )
        return EXIT_USAGE

    runner = LocalRunner(
        python=args.python,
        hash_seed=manifest.runner.hash_seed or "0",
        disabled_plugins=manifest.runner.disabled_plugins,
    )
    report = check_order_witness(
        runner,
        args.project,
        args.polluter,
        manifest.victim,
        manifest.signature,
        seed=args.seed,
        trials_per_arm=args.trials,
    )
    if args.json is not None:
        args.json.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(_summary(report))
    return EXIT_ESTABLISHED if report.established else EXIT_NOT_ESTABLISHED


def _summary(report: WitnessReport) -> str:
    verdict = "ESTABLISHED" if report.established else "NOT ESTABLISHED"
    alone = " ".join(r.value for r in report.results(Recipe.ALONE))
    pair = " ".join(r.value for r in report.results(Recipe.PAIR))
    reasons = sorted({t.observation.reason.value for t in report.trials if t.observation.reason})
    lines = [
        f"order witness: {verdict}",
        f"  polluter: {report.polluter}",
        f"  victim:   {report.victim}",
        f"  target:   {report.target.phase.value} {report.target.exception_type} "
        f"at {report.target.location}",
        f"  victim alone:      {alone}",
        f"  polluter, victim:  {pair}",
        f"  seed: {report.seed}",
    ]
    if reasons:
        lines.append(f"  invalid trials:    {', '.join(reasons)}")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
