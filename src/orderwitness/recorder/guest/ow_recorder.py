"""OrderWitness recorder: a dependency-free pytest plugin that runs inside the test guest.

It appends one JSON object per line to the file named by ``--ow-events``,
describing what pytest actually did: the session environment, every phase
report and the final exit status. The controller reads this stream instead of
trusting the guest's own summary.

Compatibility contract: this module is imported by the *project's*
interpreter, which can be much older than the controller's. It must stay
standard-library only, keep Python 3.6-compatible syntax (no
``from __future__ import annotations``, no walrus operator, no builtin generics
or ``X | Y`` in annotations, string annotations for pytest types) and rely only
on hooks available since pytest 4.6. It must never import ``orderwitness``.

Invocation contract: pass options as ``--ow-events=PATH`` and
``--ow-order=PATH`` (one token each) together with ``--rootdir=PROJECT``.
pytest determines its root directory before ``-p`` plugins register their
options, so a separate ``PATH`` argument would be mistaken for a test path and
shift every node ID.
"""

import hashlib
import json
import os
import platform
import re
import traceback
from types import TracebackType
from typing import IO, Any, Dict, Generator, List, Optional, Set, Tuple

import pytest

RECORDER_VERSION = 1
MAX_MESSAGE_CHARS = 4096
_HEX_ADDRESS = re.compile(r"0x[0-9a-fA-F]+")
_THIRD_PARTY_DIRS = ("site-packages", "dist-packages")
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
_BOUNDARY_MODES = ("restore", "transfer")
_MODES = ("restore", "transfer", "capture")


def pytest_addoption(parser: "pytest.Parser") -> None:
    group = parser.getgroup("orderwitness", "OrderWitness recorder")
    group.addoption(
        "--ow-events",
        dest="ow_events",
        default=None,
        metavar="PATH",
        help="Append JSON-lines run events to PATH.",
    )
    group.addoption(
        "--ow-order",
        dest="ow_order",
        default=None,
        metavar="PATH",
        help="Run exactly the node IDs listed in PATH (one per line), in that order.",
    )
    group.addoption(
        "--ow-intervention",
        dest="ow_intervention",
        default=None,
        metavar="PATH",
        help="Apply the state intervention described by the JSON file at PATH.",
    )


def pytest_configure(config: "pytest.Config") -> None:
    path = config.getoption("ow_events")
    if path:
        config.pluginmanager.register(Recorder(config, path), "ow_recorder_instance")


class Recorder:
    """Writes the event stream for one pytest session."""

    def __init__(self, config: "pytest.Config", path: str) -> None:
        self._config = config
        self._root = _project_root(config)
        self._stream: IO[str] = open(path, "a", encoding="utf-8")  # noqa: SIM115
        self._seq = 0
        self._intervention = _read_intervention(config.getoption("ow_intervention"))
        # The clean state, taken before any test runs, is what a restore puts back.
        self._snapshot: Optional[Dict[str, Any]] = None
        if self._intervention is not None and self._intervention["mode"] in ("restore", "capture"):
            self._snapshot = _env_state(self._intervention["name"])
        self._emit(
            "session_start",
            recorder_version=RECORDER_VERSION,
            python=platform.python_version(),
            pytest=pytest.__version__,
            hash_seed=os.environ.get("PYTHONHASHSEED"),
            plugins=_plugin_versions(config),
        )

    def _emit(self, event: str, **fields: Any) -> None:
        self._seq += 1
        record: Dict[str, Any] = dict(fields)
        record["event"] = event
        record["seq"] = self._seq
        self._stream.write(json.dumps(record, sort_keys=True) + "\n")
        self._stream.flush()

    @pytest.hookimpl(tryfirst=True)
    def pytest_runtest_setup(self, item: "pytest.Item") -> None:
        """Apply a boundary intervention immediately before the victim's setup."""
        spec = self._intervention
        if spec is None or spec["mode"] not in _BOUNDARY_MODES or item.nodeid != spec["node"]:
            return
        name = spec["name"]
        before = _env_state(name)
        state = self._snapshot if spec["mode"] == "restore" else _read_state(spec["state_path"])
        if state is None:  # pragma: no cover - a restore always has its snapshot
            raise RuntimeError("ow-recorder: no state to apply")
        _apply_env(name, state)
        # Only whether the state changed is recorded; the value never leaves the guest.
        self._emit(
            "intervention",
            mode=spec["mode"],
            kind="env",
            name=name,
            node=item.nodeid,
            changed=before != state,
        )

    def pytest_runtest_logreport(self, report: "pytest.TestReport") -> None:
        """Capture the key's state once the donor node's teardown has finished."""
        spec = self._intervention
        if spec is None or spec["mode"] != "capture":
            return
        if report.nodeid != spec["node"] or report.when != "teardown":
            return
        state = _env_state(spec["name"])
        _write_state(spec["state_path"], state)
        self._emit(
            "intervention",
            mode="capture",
            kind="env",
            name=spec["name"],
            node=report.nodeid,
            changed=state != self._snapshot,
        )

    def pytest_collectreport(self, report: "pytest.CollectReport") -> None:
        if report.failed:
            self._emit("collect_error", nodeid=report.nodeid)

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(
        self, session: "pytest.Session", config: "pytest.Config", items: "List[pytest.Item]"
    ) -> None:
        collected = len(items)
        order_path = config.getoption("ow_order")
        if not order_path:
            self._emit_collection(collected, None, items, [], [])
            return

        requested = _read_order(order_path)
        by_id = {item.nodeid: item for item in items}
        missing = [nodeid for nodeid in requested if nodeid not in by_id]
        duplicates = sorted({nodeid for nodeid in requested if requested.count(nodeid) > 1})
        if missing or duplicates or not requested:
            items[:] = []
            self._emit_collection(collected, requested, items, missing, duplicates)
            pytest.exit("ow-recorder: requested order cannot be run exactly", returncode=4)

        wanted = set(requested)
        deselected = [item for item in items if item.nodeid not in wanted]
        if deselected:
            config.hook.pytest_deselected(items=deselected)
        items[:] = [by_id[nodeid] for nodeid in requested]
        self._emit_collection(collected, requested, items, [], [])

    def _emit_collection(
        self,
        collected: int,
        requested: "List[str] | None",
        items: "List[pytest.Item]",
        missing: List[str],
        duplicates: List[str],
    ) -> None:
        self._emit(
            "collection",
            collected=collected,
            requested=requested,
            selected=[item.nodeid for item in items],
            missing=missing,
            duplicates=duplicates,
        )

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(
        self, item: "pytest.Item", call: "pytest.CallInfo[None]"
    ) -> "Generator[None, Any, None]":
        outcome = yield
        report = outcome.get_result()
        signature = None
        if report.failed and call.excinfo is not None:
            signature = _signature(call.excinfo, report.when, self._root)
        self._emit(
            "phase",
            nodeid=report.nodeid,
            when=report.when,
            outcome=_outcome(report),
            duration=round(float(report.duration), 6),
            signature=signature,
        )

    def pytest_sessionfinish(self, session: "pytest.Session", exitstatus: int) -> None:
        self._emit("session_finish", exitstatus=int(exitstatus))

    def pytest_unconfigure(self, config: "pytest.Config") -> None:
        self._stream.close()


def _read_intervention(path: Optional[str]) -> Optional[Dict[str, Any]]:
    """Load and validate an intervention spec; an invalid spec stops the run before any test."""
    if not path:
        return None
    with open(path, encoding="utf-8") as handle:
        spec = json.load(handle)
    if not isinstance(spec, dict):
        pytest.exit("ow-recorder: invalid intervention spec", returncode=4)
    mode, name = spec.get("mode"), spec.get("name")
    valid = (
        mode in _MODES
        and spec.get("kind") == "env"
        and isinstance(name, str)
        and _ENV_NAME.fullmatch(name) is not None
        and isinstance(spec.get("node"), str)
        and (mode == "restore" or isinstance(spec.get("state_path"), str))
    )
    if not valid:
        pytest.exit("ow-recorder: invalid intervention spec", returncode=4)
    return spec


def _env_state(name: str) -> Dict[str, Any]:
    value = os.environ.get(name)
    return {"present": value is not None, "value": value}


def _apply_env(name: str, state: Dict[str, Any]) -> None:
    if state.get("present"):
        os.environ[name] = str(state["value"])
    else:
        os.environ.pop(name, None)


def _write_state(path: str, state: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(state, handle)


def _read_state(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        state = json.load(handle)
    if not isinstance(state, dict) or not isinstance(state.get("present"), bool):
        raise ValueError("ow-recorder: invalid state file")
    return state


def _project_root(config: "pytest.Config") -> str:
    root = getattr(config, "rootpath", None)  # pytest >= 6.1
    if root is None:
        root = getattr(config, "rootdir")  # noqa: B009 - only older pytest has this
    return os.path.realpath(str(root))


def _read_order(path: str) -> List[str]:
    """Node IDs, one per line. Only line endings are stripped: IDs may contain spaces."""
    with open(path, encoding="utf-8") as handle:
        return [line.rstrip("\r\n") for line in handle if line.rstrip("\r\n")]


def _signature(
    excinfo: "pytest.ExceptionInfo[BaseException]", when: str, root: str
) -> Dict[str, Any]:
    """Normalized failure signature. Only a hash of the message leaves the guest."""
    exc_type = excinfo.type
    module = getattr(exc_type, "__module__", None) or "builtins"
    qualname = getattr(exc_type, "__qualname__", None) or exc_type.__name__
    try:
        message = str(excinfo.value)
    except Exception:  # a broken __str__ must not break recording
        message = "<unprintable exception>"
    normalized = " ".join(_HEX_ADDRESS.sub("0x?", message).split())[:MAX_MESSAGE_CHARS]
    return {
        "phase": when,
        "exception_type": f"{module}.{qualname}",
        "location": _innermost_project_frame(excinfo.tb, root),
        "message_fingerprint": hashlib.sha256(normalized.encode("utf-8", "replace")).hexdigest(),
    }


def _innermost_project_frame(tb: Optional[TracebackType], root: str) -> Optional[str]:
    """``path:line`` of the deepest frame inside the project, relative to its root.

    Frames from the standard library, installed packages (even a virtualenv
    inside the project) and pytest itself are skipped, so the location is the
    project line that failed and is stable across machines.
    """
    location = None
    for frame in traceback.extract_tb(tb):
        if frame.filename.startswith("<") or frame.lineno is None:
            continue
        relative = os.path.relpath(os.path.realpath(frame.filename), root)
        parts = relative.split(os.sep)
        if parts[0] == os.pardir or any(part in _THIRD_PARTY_DIRS for part in parts):
            continue
        location = "{}:{}".format("/".join(parts), frame.lineno)
    return location


def _outcome(report: "pytest.TestReport") -> str:
    """Map a report to passed/failed/skipped/xfailed/xpassed."""
    if hasattr(report, "wasxfail"):
        if report.skipped:
            return "xfailed"
        if report.passed:
            return "xpassed"
    return str(report.outcome)


def _plugin_versions(config: "pytest.Config") -> List[List[str]]:
    """Installed pytest plugin distributions as sorted [name, version] pairs."""
    found: Set[Tuple[str, str]] = set()
    for _plugin, dist in config.pluginmanager.list_plugin_distinfo():
        name = getattr(dist, "project_name", None)
        if name is None:
            metadata = getattr(dist, "metadata", None)
            name = metadata["name"] if metadata is not None else None
        if name:
            found.add((str(name), str(getattr(dist, "version", "unknown"))))
    return [list(pair) for pair in sorted(found)]
