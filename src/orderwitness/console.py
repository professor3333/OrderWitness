"""Exit codes and input errors shared by the ``ow`` and ``ow-verifier`` programs."""

from __future__ import annotations

import argparse
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from pydantic import ValidationError

from orderwitness.models.incident import check_distributions, check_source_roots
from orderwitness.telemetry.export import TraceFileError, tracing

EXIT_OK = 0
EXIT_NEGATIVE = 1
EXIT_USAGE = 2
EXIT_INFRASTRUCTURE = 3
EXIT_INTERRUPTED = 130
"""128 plus SIGINT, as a shell reports a command stopped by Ctrl-C."""


class InputError(Exception):
    """The command line or its inputs were rejected; the message says why."""


def add_source_root_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--source-root",
        action="append",
        default=[],
        metavar="DIR",
        help="a project directory to put on the import path, such as src for a package kept "
        "there; repeat for more",
    )


def add_installed_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--installed",
        action="append",
        default=[],
        metavar="NAME==VERSION",
        help="let tests see the project's own package as installed, by name and version only, "
        "for code that looks itself up; repeat for more",
    )


def installed_distributions(distributions: Sequence[str]) -> tuple[str, ...]:
    """``distributions`` as given, once each is one ``NAME==VERSION``."""
    try:
        return check_distributions(tuple(distributions))
    except ValueError as error:
        raise InputError(str(error)) from error


def existing_source_roots(project: Path, roots: Sequence[str]) -> tuple[str, ...]:
    """``roots`` as given, once each is a plain path to a directory in ``project``."""
    try:
        checked = check_source_roots(tuple(roots))
    except ValueError as error:
        raise InputError(str(error)) from error
    for root in checked:
        if not (project / root).is_dir():
            raise InputError(f"source root not found in the project: {root}")
    return checked


@contextmanager
def traced(path: Path | None, service: str) -> Iterator[None]:
    """Trace the command into ``path`` when one is given (ADR 0038), else run it as it is."""
    if path is None:
        yield
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise InputError(f"the trace file {path} cannot be written: {error.strerror}") from error
    try:
        with tracing(path, service):
            yield
    except TraceFileError as error:
        raise InputError(str(error)) from error


def describe(error: ValueError) -> str:
    """A concise reason for a rejected input, without pydantic's boilerplate and links."""
    if not isinstance(error, ValidationError):
        return str(error)
    reasons = []
    for detail in error.errors():
        message = str(detail["msg"]).removeprefix("Value error, ")
        location = ".".join(str(part) for part in detail["loc"])
        reasons.append(f"{location}: {message}" if location else message)
    if len(reasons) == 1:
        return reasons[0]
    return "\n".join(f"  - {reason}" for reason in reasons)
