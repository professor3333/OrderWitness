"""The guest-side pytest command line and its inputs, shared by every runner."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from pydantic import TypeAdapter

from orderwitness.models.incident import NodeId, split_distribution
from orderwitness.recorder import PLUGIN_MODULE
from orderwitness.recorder.events import EventStreamError, RecorderEvent, parse_events
from orderwitness.sandbox.intervention import HandleState
from orderwitness.sandbox.process import Execution

_NODE_ID = TypeAdapter[str](NodeId)


@dataclass(frozen=True)
class GuestSession:
    """One pytest session in the guest: how it ended and what the recorder saw."""

    execution: Execution
    events: tuple[RecorderEvent, ...]
    stream_error: str | None
    image: str | None = None
    captured: HandleState | None = None


def validate_order(order: Sequence[str]) -> tuple[str, ...]:
    """Validate every node ID so nothing option-like reaches a command line."""
    requested = tuple(_NODE_ID.validate_python(nodeid) for nodeid in order)
    if not requested:
        raise ValueError("order must contain at least one node ID")
    return requested


def validate_paths(paths: Sequence[str]) -> tuple[str, ...]:
    """Project-relative collection paths: no options, no absolute paths, no '..'."""
    checked = []
    for path in paths:
        _NODE_ID.validate_python(path)
        pure = PurePosixPath(path)
        if pure.is_absolute() or ".." in pure.parts or "::" in path:
            raise ValueError(f"collection path must be a relative project path: {path!r}")
        checked.append(path)
    return tuple(checked)


def collection_paths(requested: Sequence[str]) -> tuple[str, ...]:
    """The files that hold the requested nodes, in first-seen order."""
    return tuple(dict.fromkeys(nodeid.split("::", 1)[0] for nodeid in requested))


def import_path(first: str, project: str, source_roots: Sequence[str]) -> str:
    """``PYTHONPATH`` for a replay: ``first``, which nothing may shadow, then the source roots."""
    return ":".join([first, *(f"{project}/{root}" for root in source_roots)])


def write_distributions(directory: Path, distributions: Sequence[str]) -> None:
    """Metadata that says the project is installed, in a directory on the import path.

    Name and version only: no files, requirements or entry points, so nothing is imported or
    run because of it. The folder is named as an installer names it.
    """
    for distribution in distributions:
        name, version = split_distribution(distribution)
        folder = f"{re.sub(r'[-_.]+', '_', name)}-{version.replace('-', '_')}.dist-info"
        (directory / folder).mkdir()
        (directory / folder / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n", encoding="utf-8"
        )


def order_file_text(requested: Sequence[str]) -> str:
    return "".join(f"{nodeid}\n" for nodeid in requested)


def pytest_argv(
    python: str,
    *,
    rootdir: str,
    events_path: str,
    order_path: str | None,
    paths: Sequence[str],
    disabled_plugins: Sequence[str] = (),
    collect_only: bool = False,
    intervention_path: str | None = None,
    observe_path: str | None = None,
    bare_command_line: bool = False,
) -> list[str]:
    """pytest invocation honouring the recorder's single-token option contract.

    Paths are strings because they are interpreted where the guest runs, which
    for a container is not the controller's filesystem. Without an order file
    the recorder records pytest's natural order.
    """
    argv = [python, "-m", "pytest", "-p", PLUGIN_MODULE, "-p", "no:cacheprovider"]
    for name in disabled_plugins:
        argv += ["-p", f"no:{name}"]
    argv += [f"--rootdir={rootdir}", f"--ow-events={events_path}"]
    if order_path is not None:
        argv.append(f"--ow-order={order_path}")
    if intervention_path is not None:
        argv.append(f"--ow-intervention={intervention_path}")
    if observe_path is not None:
        argv.append(f"--ow-observe={observe_path}")
    if bare_command_line:
        argv.append("--ow-bare-argv")
    if collect_only:
        argv.append("--collect-only")
    argv.append("-q")
    argv += list(paths)
    return argv


def observe_spec_text(node: str) -> str:
    """The recorder's observe spec: compare project attributes right before ``node``'s setup."""
    return json.dumps({"node": _NODE_ID.validate_python(node)})


MAX_EVENT_BYTES = 64 * 1024 * 1024
"""The largest event stream read; the recorder writes a few kilobytes per test."""


def read_events(path: Path) -> tuple[tuple[RecorderEvent, ...], str | None]:
    """The parsed event stream, or an error message when it is missing, too large or malformed.

    An empty file counts as missing: the runner creates it before the guest starts.
    """
    size = path.stat().st_size if path.exists() else 0
    if size == 0:
        return (), "recorder produced no event stream"
    if size > MAX_EVENT_BYTES:
        return (), f"the event stream is larger than {MAX_EVENT_BYTES // (1024 * 1024)} MiB"
    try:
        return parse_events(path.read_bytes()), None
    except EventStreamError as error:
        return (), str(error)
