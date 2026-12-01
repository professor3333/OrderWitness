"""The guest-side pytest command line and its inputs, shared by every runner."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from pydantic import TypeAdapter

from orderwitness.models.incident import NodeId
from orderwitness.recorder import PLUGIN_MODULE
from orderwitness.recorder.events import EventStreamError, RecorderEvent, parse_events

_NODE_ID = TypeAdapter[str](NodeId)


def validate_order(order: Sequence[str]) -> tuple[str, ...]:
    """Validate every node ID so nothing option-like reaches a command line."""
    requested = tuple(_NODE_ID.validate_python(nodeid) for nodeid in order)
    if not requested:
        raise ValueError("order must contain at least one node ID")
    return requested


def order_file_text(requested: Sequence[str]) -> str:
    return "".join(f"{nodeid}\n" for nodeid in requested)


def pytest_argv(
    python: str,
    *,
    rootdir: str,
    events_path: str,
    order_path: str,
    requested: Sequence[str],
    disabled_plugins: Sequence[str] = (),
) -> list[str]:
    """pytest invocation honouring the recorder's single-token option contract.

    Paths are strings because they are interpreted where the guest runs, which
    for a container is not the controller's filesystem.
    """
    argv = [python, "-m", "pytest", "-p", PLUGIN_MODULE, "-p", "no:cacheprovider"]
    for name in disabled_plugins:
        argv += ["-p", f"no:{name}"]
    argv += [f"--rootdir={rootdir}", f"--ow-events={events_path}", f"--ow-order={order_path}", "-q"]
    # Collect only the files that hold requested nodes; the order file decides the rest.
    argv += list(dict.fromkeys(nodeid.split("::", 1)[0] for nodeid in requested))
    return argv


def read_events(path: Path) -> tuple[tuple[RecorderEvent, ...], str | None]:
    """The parsed event stream, or an error message when it is missing or malformed."""
    if not path.exists():
        return (), "recorder produced no event stream"
    try:
        return parse_events(path.read_bytes()), None
    except EventStreamError as error:
        return (), str(error)
