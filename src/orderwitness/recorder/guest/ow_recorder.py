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

import json
import os
import platform
from typing import IO, Any, Dict, Generator, List, Set, Tuple

import pytest

RECORDER_VERSION = 1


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


def pytest_configure(config: "pytest.Config") -> None:
    path = config.getoption("ow_events")
    if path:
        config.pluginmanager.register(Recorder(config, path), "ow_recorder_instance")


class Recorder:
    """Writes the event stream for one pytest session."""

    def __init__(self, config: "pytest.Config", path: str) -> None:
        self._config = config
        self._stream: IO[str] = open(path, "a", encoding="utf-8")  # noqa: SIM115
        self._seq = 0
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
        self._emit(
            "phase",
            nodeid=report.nodeid,
            when=report.when,
            outcome=_outcome(report),
            duration=round(float(report.duration), 6),
        )

    def pytest_sessionfinish(self, session: "pytest.Session", exitstatus: int) -> None:
        self._emit("session_finish", exitstatus=int(exitstatus))

    def pytest_unconfigure(self, config: "pytest.Config") -> None:
        self._stream.close()


def _read_order(path: str) -> List[str]:
    """Node IDs, one per line. Only line endings are stripped: IDs may contain spaces."""
    with open(path, encoding="utf-8") as handle:
        return [line.rstrip("\r\n") for line in handle if line.rstrip("\r\n")]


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
