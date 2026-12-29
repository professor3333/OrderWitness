"""Command-line entry point for ``ow-curate``, the curator's screening tools."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from orderwitness import __version__
from orderwitness.console import (
    EXIT_INFRASTRUCTURE,
    EXIT_NEGATIVE,
    EXIT_OK,
    EXIT_USAGE,
    InputError,
    add_installed_option,
    add_source_root_option,
    describe,
    existing_source_roots,
    installed_distributions,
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
from orderwitness.curation.system_lock import SystemLockError, lock_packages
from orderwitness.inventory.document import (
    INVENTORY_NAME,
    ImageRecipe,
    InventoryError,
    Package,
    inventory_document,
    packages,
    properties,
    render,
    stale_pins,
)
from orderwitness.inventory.osv import OsvError, advisories
from orderwitness.inventory.reading import read_image
from orderwitness.inventory.scan import scan_report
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

    system = commands.add_parser(
        "system-lock",
        help="lock the Debian packages a guest image needs, such as git",
        description=(
            "Resolve the packages and what they need beyond the base image, from one dated "
            "snapshot of Debian's archive, and write every archive's path and SHA-256 for amd64 "
            "and arm64. Resolving runs apt in the base image, with network access."
        ),
    )
    system.add_argument("packages", nargs="+", metavar="PACKAGE")
    system.add_argument("--base", required=True, metavar="IMAGE", help="pinned by digest")
    system.add_argument("--snapshot", required=True, metavar="YYYYMMDDTHHMMSSZ")
    system.add_argument("--out", type=Path, required=True)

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

    listing = commands.add_parser(
        "inventory",
        help="read what is installed in recipe images and write each recipe's inventory",
        description=(
            "Read each recipe's built image from inside, under the replay boundary, and write "
            "its CycloneDX inventory beside the recipe. With --check, write nothing and say "
            "whether each inventory is what the image holds now."
        ),
    )
    listing.add_argument("names", nargs="*", metavar="RECIPE", help="default: every recipe")
    listing.add_argument("--root", type=Path, default=Path(), help="the repository (default: .)")
    listing.add_argument("--check", action="store_true", help="compare; write nothing")
    listing.add_argument("--jobs", type=int, default=1, help="images read at once (default: 1)")

    scan = commands.add_parser(
        "scan",
        help="ask OSV about every package in the recipe inventories",
        description=(
            "Send the public names and versions of the inventories' packages to OSV and write "
            "a dated report. Nothing else is sent. A finding informs an image's approval; it "
            "does not block it."
        ),
    )
    scan.add_argument("--root", type=Path, default=Path(), help="the repository (default: .)")
    scan.add_argument("--out", type=Path, required=True, help="the report file to write")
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
    add_source_root_option(parser)
    add_installed_option(parser)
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
        "system-lock": _run_system_lock,
        "draft": _run_draft,
        "control": _run_control,
        "record": _run_record,
        "summary": _run_summary,
        "inventory": _run_inventory,
        "scan": _run_scan,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        return EXIT_OK
    try:
        return handler(args)
    except (InputError, DatasetError, LedgerError, InventoryError, SystemLockError) as error:
        print(f"ow-curate {args.command}: {error}", file=sys.stderr)
        return EXIT_USAGE
    except ValidationError as error:
        print(f"ow-curate {args.command}: {describe(error)}", file=sys.stderr)
        return EXIT_USAGE
    except ContainerRunnerError as error:
        print(f"ow-curate {args.command}: container failed: {error}", file=sys.stderr)
        return EXIT_INFRASTRUCTURE
    except OsvError as error:
        print(f"ow-curate {args.command}: {error}", file=sys.stderr)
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
        source_roots=existing_source_roots(args.project, args.source_root),
        distributions=installed_distributions(args.installed),
    )


def _container(image: str, config: RunnerConfig) -> ContainerRunner:
    """A runner for this environment, at the limit every confirmation uses."""
    return ContainerRunner.for_config(image, config)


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


def _image_recipes(root: Path, names: Sequence[str]) -> list[ImageRecipe]:
    recipes = root / "recipes"
    found = sorted(d.name for d in recipes.iterdir() if (d / "source.json").is_file())
    unknown = sorted(set(names) - set(found))
    if unknown:
        raise InputError(f"no such recipe: {', '.join(unknown)}")
    return [ImageRecipe.load(recipes / name) for name in (names or found)]


def _read_inventory(root: Path, recipe: ImageRecipe) -> tuple[ImageRecipe, str | dict[str, Any]]:
    """The recipe's inventory read from its image now, or why it could not be read."""
    try:
        reading = read_image(ContainerRunner(image=recipe.tag))
    except ContainerRunnerError as error:
        return recipe, str(error).splitlines()[0]
    except ValidationError as error:
        return recipe, f"the image's reading is not an inventory: {describe(error)}"
    return recipe, inventory_document(recipe, root, reading)


def _run_system_lock(args: argparse.Namespace) -> int:
    text = lock_packages(args.base, args.snapshot, args.packages)
    args.out.write_text(text)
    archives = sum(not line.startswith("#") for line in text.splitlines())
    print(f"wrote {args.out}: {archives} archives for amd64 and arm64")
    return EXIT_OK


def _run_inventory(args: argparse.Namespace) -> int:
    if args.jobs < 1:
        raise InputError("--jobs must be at least 1")
    recipes = _image_recipes(args.root, args.names)
    failed = differ = 0
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        readings = pool.map(lambda recipe: _read_inventory(args.root, recipe), recipes)
        for recipe, document in readings:
            path = args.root / "recipes" / recipe.name / INVENTORY_NAME
            shown = path.relative_to(args.root) if path.is_relative_to(args.root) else path
            if isinstance(document, str):
                failed += 1
                print(f"{recipe.name}: NOT READ: {document}")
                continue
            text = render(document)
            if args.check:
                same = path.is_file() and path.read_text() == text
                differ += not same
                print(f"{recipe.name}: {'same as' if same else 'DIFFERS from'} {shown}")
                continue
            path.write_text(text)
            print(f"{recipe.name}: wrote {shown} ({_contents(document)})")
    if failed:
        print(f"{failed} of {len(recipes)} images could not be read; build them first")
        return EXIT_INFRASTRUCTURE
    if differ:
        print(f"{differ} of {len(recipes)} inventories differ from their images")
        return EXIT_NEGATIVE
    return EXIT_OK


def _contents(document: dict[str, Any]) -> str:
    purls = [component["purl"] for component in document["components"]]
    python = sum(purl.startswith("pkg:pypi/") for purl in purls)
    platform = properties(document["metadata"])["platform"]
    return f"{python} Python distributions, {len(purls) - python} Debian packages, {platform}"


def _run_scan(args: argparse.Namespace) -> int:
    inventories: dict[str, list[Package]] = {}
    for recipe in _image_recipes(args.root, ()):
        path = args.root / "recipes" / recipe.name / INVENTORY_NAME
        if not path.is_file():
            raise InventoryError(f"{recipe.name} has no inventory; run ow-curate inventory")
        document = json.loads(path.read_text())
        stale = stale_pins(document, recipe, args.root)
        if stale:
            raise InventoryError(f"{recipe.name}'s inventory is stale ({', '.join(stale)})")
        inventories[recipe.name] = packages(document)
    asked = sorted({package for found in inventories.values() for package in found})
    scanned_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"asking OSV about {len(asked)} packages from {len(inventories)} inventories")
    found = advisories(asked)
    report = scan_report(
        inventories, found, scanned_at=scanned_at, client=f"orderwitness {__version__}"
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    for ecosystem, counts in report["by_ecosystem"].items():
        print(
            f"  {ecosystem}: {counts['affected_packages']} of {counts['packages']} packages "
            f"have advisories ({counts['advisories']} advisories)"
        )
    print(f"wrote {args.out}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
