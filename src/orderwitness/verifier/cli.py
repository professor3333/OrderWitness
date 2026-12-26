"""Command-line entry point for ``ow-verifier``, the independent verifier.

Run it under its own operating-system account: its key directory holds the
only copy of the signing key, and the controller (``ow``) never reads it.
"""

from __future__ import annotations

import argparse
import os
import pwd
import stat
import sys
from collections.abc import Callable, Sequence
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
    traced,
)
from orderwitness.models.candidate import Candidate
from orderwitness.models.enums import Verdict
from orderwitness.probe.mechanism import EXPECTED
from orderwitness.sandbox import ContainerRunnerError, engine_version
from orderwitness.telemetry.export import VERIFIER
from orderwitness.verifier.keys import (
    PRIVATE_KEY_FILE,
    PUBLIC_KEY_FILE,
    generate_key,
    load_private_key,
)
from orderwitness.verifier.manifest import SignedVerdict
from orderwitness.verifier.service import verify_candidate
from orderwitness.verifier.signing import key_id, load_public_key

DEFAULT_KEY_DIR = Path.home() / ".config" / "orderwitness-verifier"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ow-verifier",
        description=(
            "The independent verifier. It re-checks a frozen candidate, runs every arm itself "
            "in fresh containers with a schedule it chooses, and signs the verdict with a key "
            "the controller never sees."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    verify = commands.add_parser(
        "verify",
        help="verify a frozen candidate and write a signed verdict",
        description=(
            "Exit status 0 means the mechanism is supported and 1 means any other verdict: "
            "order witness only, inconclusive, or stale. Exit status 2 means the input was "
            "rejected and 3 means the replay infrastructure failed; neither signs anything."
        ),
    )
    _add_key_dir(verify)
    verify.add_argument("--candidate", type=Path, required=True, help="frozen candidate (JSON)")
    verify.add_argument("--project", type=Path, required=True, help="project root to replay")
    verify.add_argument("--out", type=Path, required=True, help="where to write the verdict")
    verify.add_argument(
        "--trace",
        type=Path,
        metavar="PATH",
        help="append OpenTelemetry spans of the verification to a local file, as OTLP JSON lines",
    )

    init = commands.add_parser("init", help="create this verifier's signing key")
    _add_key_dir(init)

    public = commands.add_parser("public-key", help="print the public key that checks verdicts")
    _add_key_dir(public)

    doctor = commands.add_parser(
        "doctor",
        help="check that this verifier is ready and separated from the controller",
        description=(
            "Check the signing key's ownership and permissions, whether the verifier runs under a "
            "different account than the controller, and whether the container engine answers. "
            "Exit status 0 means every check passed."
        ),
    )
    _add_key_dir(doctor)
    doctor.add_argument(
        "--controller-user", help="the account the controller (ow) runs as, to check separation"
    )

    return parser


def _add_key_dir(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--key-dir",
        type=Path,
        default=DEFAULT_KEY_DIR,
        help=f"directory holding the signing key (default: {DEFAULT_KEY_DIR})",
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers: dict[str, Callable[[argparse.Namespace], int]] = {
        "init": _run_init,
        "public-key": _run_public_key,
        "doctor": _run_doctor,
        "verify": _run_verify,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        return EXIT_OK
    try:
        return handler(args)
    except InputError as error:
        print(f"ow-verifier {args.command}: {error}", file=sys.stderr)
        return EXIT_USAGE
    except ContainerRunnerError as error:
        print(f"ow-verifier {args.command}: replay infrastructure failed: {error}", file=sys.stderr)
        return EXIT_INFRASTRUCTURE


def _run_init(args: argparse.Namespace) -> int:
    try:
        public_path = generate_key(args.key_dir)
    except FileExistsError as error:
        raise InputError(str(error)) from error
    public = load_public_key(public_path.read_bytes())
    print(f"created verifier key in {args.key_dir}")
    print(f"  key id:     {key_id(public)}")
    print(f"  public key: {public_path}")
    print("Share the public key; anyone can check verdicts with: ow check --public-key FILE ...")
    return EXIT_OK


def _run_public_key(args: argparse.Namespace) -> int:
    path = args.key_dir / PUBLIC_KEY_FILE
    try:
        sys.stdout.write(path.read_text())
    except OSError as error:
        raise InputError(f"no verifier key: run 'ow-verifier init' first ({error})") from error
    return EXIT_OK


def _run_doctor(args: argparse.Namespace) -> int:
    checks = doctor_checks(args.key_dir, args.controller_user)
    for passed, message in checks:
        mark = {True: "ok  ", False: "FAIL", None: "note"}[passed]
        print(f"[{mark}] {message}")
    print(
        "note: an administrator can still read any file with sudo. Account separation keeps the "
        "key from the controller process, not from the machine's owner."
    )
    return EXIT_OK if all(passed is not False for passed, _ in checks) else EXIT_NEGATIVE


def doctor_checks(key_dir: Path, controller_user: str | None) -> list[tuple[bool | None, str]]:
    """Each check as (passed, message); passed is None for an informational line."""
    uid = os.getuid()
    me = pwd.getpwuid(uid).pw_name
    checks: list[tuple[bool | None, str]] = [(None, f"verifier runs as {me} (uid {uid})")]
    key = key_dir / PRIVATE_KEY_FILE
    if not key.is_file():
        checks.append((False, f"no signing key in {key_dir}: run 'ow-verifier init'"))
    else:
        key_stat, dir_stat = key.stat(), key_dir.stat()
        checks.append(
            (
                key_stat.st_uid == uid and dir_stat.st_uid == uid,
                f"the key and its directory belong to {me}",
            )
        )
        checks.append(
            (
                stat.S_IMODE(key_stat.st_mode) & 0o077 == 0
                and stat.S_IMODE(dir_stat.st_mode) & 0o077 == 0,
                "no other account can read the key or list its directory",
            )
        )
    if controller_user is None:
        checks.append((None, "separation not checked: pass --controller-user NAME"))
    else:
        try:
            controller_uid = pwd.getpwnam(controller_user).pw_uid
        except KeyError as error:
            raise InputError(f"no such account: {controller_user}") from error
        separate = controller_uid != uid
        checks.append(
            (
                separate,
                f"the controller runs as {controller_user} (uid {controller_uid}), "
                + ("a different account" if separate else "the same account"),
            )
        )
    version = engine_version()
    if version is None:
        checks.append((False, "container engine does not answer: start Docker or OrbStack"))
    else:
        checks.append((True, f"container engine answers (version {version})"))
    return checks


def _run_verify(args: argparse.Namespace) -> int:
    try:
        candidate = Candidate.model_validate_json(args.candidate.read_bytes())
    except OSError as error:
        raise InputError(f"cannot read candidate: {error}") from error
    except ValidationError as error:
        raise InputError(f"invalid candidate:\n{describe(error)}") from error
    if not args.project.is_dir():
        raise InputError(f"project directory not found: {args.project}")
    try:
        private_key = load_private_key(args.key_dir)
    except FileNotFoundError as error:
        raise InputError("no verifier key: run 'ow-verifier init' first") from error
    except (PermissionError, ValueError) as error:
        raise InputError(f"unusable verifier key: {error}") from error
    with traced(args.trace, VERIFIER):
        signed = verify_candidate(candidate, args.project, private_key)
    args.out.write_text(signed.model_dump_json(indent=2) + "\n")
    print(summary(signed, args.out))
    return EXIT_OK if signed.statement.verdict is Verdict.MECHANISM_SUPPORTED else EXIT_NEGATIVE


def summary(signed: SignedVerdict, out: Path) -> str:
    statement = signed.statement
    candidate = statement.candidate
    lines = [
        f"verifier: {statement.verdict.value.replace('_', ' ').upper()}",
        f"  candidate: {statement.candidate_digest[:16]}",
        f"  polluter:  {candidate.polluter}",
        f"  victim:    {candidate.incident.victim}",
        f"  handle:    {candidate.handle}",
    ]
    if statement.report is not None:
        lines.append(f"  schedule seed {statement.report.seed}, chosen by the verifier:")
        for recipe, expected in EXPECTED.items():
            results = statement.report.results(recipe)
            matching = sum(result is expected for result in results)
            lines.append(f"    {recipe.value:<9}{matching}/{len(results)} {expected.value}")
    for reason in statement.stale_reasons:
        lines.append(f"  stale: {reason.value.replace('_', ' ')}")
    identity = statement.verifier
    lines += [
        f"  signed by key {identity.key_id[:16]} as uid {identity.os_uid}",
        f"  wrote {out}",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
