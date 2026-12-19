"""Command-line entry point for ``ow-curate``, the curator's screening tools."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from orderwitness import __version__
from orderwitness.console import (
    EXIT_INFRASTRUCTURE,
    EXIT_NEGATIVE,
    EXIT_OK,
    EXIT_USAGE,
    InputError,
    describe,
)
from orderwitness.curation.controls import ControlKind, ControlReport, draft_control
from orderwitness.curation.incident import DEFAULT_UNRELATED, DraftStatus, draft_incident
from orderwitness.curation.incident import runner_config as make_runner_config
from orderwitness.curation.ipflakies import (
    MINIMIZED_MD5,
    DatasetError,
    Exclusion,
    ScreeningSample,
    load_rows,
    sample,
)
from orderwitness.curation.screening import (
    LedgerError,
    PairOutcome,
    ScreeningRecord,
    ScreeningStatus,
    append_record,
    read_records,
    summary,
)
from orderwitness.curation.survey import survey
from orderwitness.models.incident import RunnerConfig, Workspace
from orderwitness.probe.confirm import confirm_incident
from orderwitness.probe.witness import Recipe
from orderwitness.sandbox import ContainerRunner, ContainerRunnerError
from orderwitness.sandbox.container import DEFAULT_TIMEOUT_S


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ow-curate",
        description=(
            "Screen dataset candidates into benchmark incidents: draw a pre-registered sample, "
            "survey a fetched project, draft an incident from a recorded pair, and keep the "
            "screening ledger. Candidate projects run only in containers."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    draw = commands.add_parser("sample", help="draw a seeded screening order from Minimized.csv")
    draw.add_argument("--csv", type=Path, default=Path("data/raw/Minimized.csv"))
    draw.add_argument("--expected-md5", default=MINIMIZED_MD5, help=argparse.SUPPRESS)
    draw.add_argument("--seed", type=int, required=True, help="shuffle seed, recorded in the file")
    draw.add_argument(
        "--exclude",
        nargs=2,
        action="append",
        default=[],
        metavar=("URL", "REASON"),
        help="leave a repository out of the draw, with the reason recorded",
    )
    draw.add_argument("--out", type=Path, required=True)

    look = commands.add_parser("survey", help="gather a fetched project's recipe facts as JSON")
    look.add_argument("project", type=Path)

    draft = commands.add_parser(
        "draft",
        help="draft an incident from a recorded pair, in a container",
        description=(
            "Collect the project, check that the victim passes alone, run the polluter before "
            "the victim once to learn the target signature, and write a reconstructed incident. "
            "Exit status 0 means drafted; confirm it with ow confirm before it counts."
        ),
    )
    draft.add_argument("--polluter", required=True)
    _add_drafting_arguments(draft)

    control = commands.add_parser(
        "control",
        help="draft a negative control and check it by replay, in a container",
        description=(
            "Build an incident that reports a failure its order does not support (ADR 0023), "
            "then replay the victim alone and the order, three fresh trials each at the "
            "confirmation limit. Exit status 0 means every replay gave what the kind says."
        ),
    )
    control.add_argument("--kind", choices=[k.value for k in ControlKind], required=True)
    control.add_argument("--polluter", help="for every kind except fails_alone")
    _add_drafting_arguments(control)
    control.add_argument("--json", type=Path, metavar="FILE", help="also write the replays here")

    note = commands.add_parser("record", help="append the next repository's screening outcome")
    note.add_argument("--sample", type=Path, required=True)
    note.add_argument("--ledger", type=Path, required=True)
    note.add_argument("--position", type=int, required=True)
    note.add_argument("--status", choices=[s.value for s in ScreeningStatus], required=True)
    note.add_argument("--reason", required=True)
    note.add_argument("--python-version")
    note.add_argument("--pytest-version")
    note.add_argument("--image")
    note.add_argument(
        "--duplicate-of",
        type=int,
        metavar="POSITION",
        help="for --status duplicate: the earlier position with the same repository and revision",
    )
    note.add_argument(
        "--pair",
        nargs=4,
        action="append",
        default=[],
        metavar=("VICTIM", "POLLUTER", "STATUS", "REASON"),
    )
    note.add_argument("--date", help="recorded date (default: today, UTC)")

    report = commands.add_parser("summary", help="screening yield so far")
    report.add_argument("--sample", type=Path, required=True)
    report.add_argument("--ledger", type=Path, required=True)
    return parser


def _add_drafting_arguments(parser: argparse.ArgumentParser) -> None:
    """What drafting an incident and drafting a control both need."""
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--container", required=True, metavar="IMAGE")
    parser.add_argument("--repository", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--python-version", required=True)
    parser.add_argument("--pytest-version", required=True)
    parser.add_argument("--victim", required=True)
    parser.add_argument("--seed", type=int, default=301)
    parser.add_argument("--unrelated", type=int, default=DEFAULT_UNRELATED)
    parser.add_argument("--hash-seed", default="0")
    parser.add_argument("--disable-plugin", action="append", default=[], metavar="NAME")
    parser.add_argument(
        "--env",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="a non-secret variable the project's tests need",
    )
    parser.add_argument("--path", action="append", default=[], help="limit collection to a path")
    parser.add_argument(
        "--scratch-copy",
        action="store_true",
        help="run the tests in a writable copy of the source; recorded in the incident",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_S,
        help="seconds per drafting run; raise it for an emulated image's slow first start "
        "(default: 15)",
    )
    parser.add_argument("--out", type=Path, required=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers: dict[str, Callable[[argparse.Namespace], int]] = {
        "sample": _run_sample,
        "survey": _run_survey,
        "draft": _run_draft,
        "control": _run_control,
        "record": _run_record,
        "summary": _run_summary,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        return EXIT_OK
    try:
        return handler(args)
    except (InputError, DatasetError, LedgerError) as error:
        print(f"ow-curate {args.command}: {error}", file=sys.stderr)
        return EXIT_USAGE
    except ValidationError as error:
        print(f"ow-curate {args.command}: {describe(error)}", file=sys.stderr)
        return EXIT_USAGE
    except ContainerRunnerError as error:
        print(f"ow-curate {args.command}: container failed: {error}", file=sys.stderr)
        return EXIT_INFRASTRUCTURE


def _run_sample(args: argparse.Namespace) -> int:
    rows = load_rows(args.csv, expected_md5=args.expected_md5)
    excluded = [Exclusion(url=url, reason=reason) for url, reason in args.exclude]
    drawn = sample(rows, seed=args.seed, excluded=excluded)
    args.out.write_text(drawn.model_dump_json(indent=2) + "\n")
    c = drawn.counts
    print(
        f"{c.rows} rows, {c.filtered_rows} filtered, {c.victims} victims in "
        f"{c.repositories} repositories"
    )
    for exclusion in drawn.excluded:
        print(f"  excluded {exclusion.url}: {exclusion.reason}")
    print(f"screening order (seed {drawn.seed}), {len(drawn.order)} repositories:")
    for position, repo in enumerate(drawn.order[:10]):
        print(f"  {position:>3}  {repo.url} @ {repo.revision[:7]}  ({len(repo.pairs)} victims)")
    if len(drawn.order) > 10:
        print(f"  ... {len(drawn.order) - 10} more in {args.out}")
    return EXIT_OK


def _run_survey(args: argparse.Namespace) -> int:
    if not args.project.is_dir():
        raise InputError(f"project directory not found: {args.project}")
    print(survey(args.project).model_dump_json(indent=2))
    return EXIT_OK


def _drafting_config(args: argparse.Namespace) -> RunnerConfig:
    if not args.project.is_dir():
        raise InputError(f"project directory not found: {args.project}")
    environment = {}
    for item in args.env:
        name, separator, value = item.partition("=")
        if not separator:
            raise InputError(f"--env needs NAME=VALUE, got {item!r}")
        environment[name] = value
    return make_runner_config(
        args.python_version,
        args.pytest_version,
        hash_seed=args.hash_seed,
        disabled_plugins=args.disable_plugin,
        environment=environment,
        workspace=Workspace.SCRATCH_COPY if args.scratch_copy else Workspace.READ_ONLY,
    )


def _container(image: str, config: RunnerConfig) -> ContainerRunner:
    """A runner for this environment, at the limit every confirmation uses."""
    return ContainerRunner(
        image=image,
        hash_seed=config.hash_seed or "0",
        disabled_plugins=config.disabled_plugins,
        project_environment=config.environment,
        scratch_copy=config.workspace is Workspace.SCRATCH_COPY,
    )


def _run_draft(args: argparse.Namespace) -> int:
    config = _drafting_config(args)
    runner = replace(_container(args.container, config), timeout_s=args.timeout)
    result = draft_incident(
        runner,
        args.project,
        repository=args.repository,
        revision=args.revision,
        runner_config=config,
        polluter=args.polluter,
        victim=args.victim,
        seed=args.seed,
        unrelated=args.unrelated,
        paths=args.path,
    )
    print(f"draft: {result.status.value.replace('_', ' ').upper()}")
    print(f"  {result.reason}")
    print(f"  collected: {result.collected} tests")
    if result.dropped:
        print(f"  dropped unrelated tests that did not pass: {', '.join(result.dropped)}")
    if result.incident is None:
        return EXIT_NEGATIVE
    args.out.write_text(result.incident.model_dump_json(indent=2) + "\n")
    print(f"  wrote {args.out} ({len(result.incident.order)} tests in the reconstructed order)")
    print("next: it counts only once ow confirm reproduces it in every trial:")
    print(
        f"  ow confirm --project {args.project} --incident {args.out} --container {args.container}"
    )
    return EXIT_OK if result.status is DraftStatus.DRAFTED else EXIT_NEGATIVE


def _run_control(args: argparse.Namespace) -> int:
    kind = ControlKind(args.kind)
    if (args.polluter is None) is not (kind is ControlKind.FAILS_ALONE):
        raise InputError("--polluter is needed for every kind except fails_alone")
    config = _drafting_config(args)
    runner = _container(args.container, config)
    drafted = draft_control(
        replace(runner, timeout_s=args.timeout),
        args.project,
        kind,
        repository=args.repository,
        revision=args.revision,
        runner_config=config,
        victim=args.victim,
        polluter=args.polluter,
        seed=args.seed,
        unrelated=args.unrelated,
        paths=args.path,
    )
    label = kind.value.replace("_", " ")
    print(f"control ({label}): {'DRAFTED' if drafted.incident else 'NOT DRAFTED'}")
    print(f"  {drafted.reason}")
    print(f"  collected: {drafted.collected} tests")
    if drafted.dropped:
        print(f"  dropped unrelated tests that did not pass: {', '.join(drafted.dropped)}")
    if drafted.incident is None:
        return EXIT_NEGATIVE
    args.out.write_text(drafted.incident.model_dump_json(indent=2) + "\n")
    print(f"  wrote {args.out} ({len(drafted.incident.order)} tests in the order)")
    report = ControlReport(
        schema_version=1,
        kind=kind,
        confirmation=confirm_incident(runner, args.project, drafted.incident, seed=args.seed),
    )
    if args.json is not None:
        args.json.write_text(report.model_dump_json(indent=2) + "\n")
    for recipe in (Recipe.ALONE, Recipe.PREFIX):
        seen = [t.observation for t in report.confirmation.trials if t.recipe is recipe]
        shown = ", ".join(o.reason.value if o.reason else o.result.value for o in seen)
        print(f"  {'victim alone' if recipe is Recipe.ALONE else 'captured order'}: {shown}")
    print(f"control ({label}): {'QUALIFIED' if report.qualified else 'NOT QUALIFIED'}")
    return EXIT_OK if report.qualified else EXIT_NEGATIVE


def _load_sample(path: Path) -> ScreeningSample:
    try:
        return ScreeningSample.model_validate_json(path.read_bytes())
    except OSError as error:
        raise InputError(f"cannot read sample: {error}") from error


def _run_record(args: argparse.Namespace) -> int:
    drawn = _load_sample(args.sample)
    if not 0 <= args.position < len(drawn.order):
        raise InputError(f"--position must be between 0 and {len(drawn.order) - 1}")
    repo = drawn.order[args.position]
    record = ScreeningRecord(
        schema_version=1,
        position=args.position,
        url=repo.url,
        revision=repo.revision,
        status=ScreeningStatus(args.status),
        reason=args.reason,
        python_version=args.python_version,
        pytest_version=args.pytest_version,
        image=args.image,
        pairs=tuple(
            PairOutcome(
                victim=victim, polluter=polluter, status=ScreeningStatus(status), reason=reason
            )
            for victim, polluter, status, reason in args.pair
        ),
        recorded_on=args.date or datetime.now(UTC).strftime("%Y-%m-%d"),
        duplicate_of=args.duplicate_of,
    )
    append_record(args.ledger, drawn, record)
    print(f"recorded position {record.position}: {repo.url} {record.status.value}")
    return EXIT_OK


def _run_summary(args: argparse.Namespace) -> int:
    drawn = _load_sample(args.sample)
    records = read_records(args.ledger)
    counts = summary(drawn, records)
    reproduced = counts[ScreeningStatus.REPRODUCED.value]
    print(
        f"screened {counts['screened']} of {counts['repositories']} sampled repositories"
        f" ({counts['sampled']} positions)"
    )
    for status in ScreeningStatus:
        if counts[status.value]:
            print(f"  {status.value:<20}{counts[status.value]}")
    if counts["screened"]:
        print(
            f"yield: {reproduced} of {counts['screened']} screened repositories reproduced "
            f"at least one recorded pair"
        )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
