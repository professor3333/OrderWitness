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
on hooks available since pytest 3.0. It must never import ``orderwitness``.

Invocation contract: pass options as ``--ow-events=PATH``, ``--ow-order=PATH``,
``--ow-intervention=PATH`` and ``--ow-observe=PATH`` (one token each) together
with ``--rootdir=PROJECT``.
pytest determines its root directory before ``-p`` plugins register their
options, so a separate ``PATH`` argument would be mistaken for a test path and
shift every node ID.
"""

import copy
import hashlib
import inspect
import json
import os
import platform
import re
import sys
import time
import traceback
from types import ModuleType, TracebackType
from typing import IO, TYPE_CHECKING, Any, Dict, Generator, List, Optional, Set, Tuple
from urllib.parse import unquote, urlsplit

import pytest

if TYPE_CHECKING:
    from typing import NoReturn  # not in Python 3.6.0 and 3.6.1

RECORDER_VERSION = 1
MAX_MESSAGE_CHARS = 4096
_HEX_ADDRESS = re.compile(r"0x[0-9a-fA-F]+")
_THIRD_PARTY_DIRS = ("site-packages", "dist-packages")
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
_DOTTED = r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
_ATTR_NAME = re.compile(_DOTTED + ":" + _DOTTED)
_MAX_ATTR_NAME = 256
_DISTRIBUTION = re.compile(
    r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,126}[A-Za-z0-9])?==[A-Za-z0-9][A-Za-z0-9.!+_-]{0,63}"
)
"""The controller's form of an installed distribution (``models/incident.py``)."""
_MAX_VALUE_BYTES = 64 * 1024
_MAX_DEPTH = 32
_MAX_NODES = 32 * 1024
"""More values than fit in 64 KiB of JSON: a larger structure is refused before it is printed."""
_BOUNDARY_MODES = ("restore", "transfer")
_MODES = ("restore", "transfer", "capture")
_MISSING = object()
_GONE = "gone"
_UNREPRESENTABLE = "unrepresentable"
_MAX_OBSERVED = 4096
_MAX_REPORTED = 64
_CREDENTIAL_HINTS = (
    "TOKEN",
    "SECRET",
    "PASS",
    "PWD",
    "KEY",
    "CREDENTIAL",
    "AUTH",
    "COOKIE",
    "SESSION",
    "PRIVATE",
    "CERT",
)
"""The controller's credential hints (``models/incident.py``); a unit test keeps them equal."""
_TYPE_DICT = type.__dict__["__dict__"]

_STARTING_PATH = tuple(os.path.abspath(entry) for entry in sys.path)
"""The import path as this module loads, before pytest adds test directories to it.

``-p`` plugins load before conftest files and the ``pythonpath`` setting, so these are the
directories the interpreter started with: its working directory, ``PYTHONPATH`` and the paths
of editable installs.
"""

OW_SHAM_PLACEBO = {}  # type: Dict[str, Any]
"""The sham arm's inert attribute: nothing in a project uses it, so restoring it changes nothing."""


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
    group.addoption(
        "--ow-observe",
        dest="ow_observe",
        default=None,
        metavar="PATH",
        help="Report which project attributes changed before the node named in the JSON at PATH.",
    )

    group.addoption(
        "--ow-bare-argv",
        dest="ow_bare_argv",
        action="store_true",
        default=False,
        help="Show tests a bare pytest command line, as a replay's own options are not the run's.",
    )
    if _pytest_before(3, 5):
        group.addoption(
            "--rootdir",
            dest="rootdir",
            default=None,
            metavar="PATH",
            help="The root directory, as pytest 3.5 and later take it.",
        )


@pytest.hookimpl(tryfirst=True)
def pytest_load_initial_conftests(early_config: "pytest.Config") -> None:
    """Settle the root directory and the command line before any project code can read them.

    Hiding the recorder's part of the command line does not affect pytest, which took its own copy
    of the arguments before this. A replay without ``--ow-bare-argv`` leaves the command line
    alone, so older incidents replay as before.
    """
    options = early_config.known_args_namespace
    if _pytest_before(3, 5) and options.rootdir:
        _set_rootdir(early_config, options.rootdir)
    if options.ow_bare_argv:
        sys.argv[1:] = []
    elif options.ow_events and not options.ow_order and not options.collectonly:
        sys.argv[1:] = _without_own_options(sys.argv[1:])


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
        self._observe_node = _read_observe(config.getoption("ow_observe"))
        self._observation: Optional[_Observation] = None
        # The clean state, taken before any test runs, is what a restore puts back. An
        # environment key is read now; an attribute waits until collection has imported the
        # project's modules in pytest's own order (see pytest_collection_finish).
        self._snapshot: Optional[Dict[str, Any]] = None
        spec = self._intervention
        if spec is not None and spec["mode"] in ("restore", "capture") and spec["kind"] == "env":
            self._snapshot = _env_state(spec["name"])
        roots = _source_roots(self._root)
        installed = _own_distributions(self._root)
        self._emit(
            "session_start",
            **({"source_roots": roots} if roots else {}),
            **({"distributions": installed} if installed else {}),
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
        """Observe, then apply a boundary intervention, immediately before the victim's setup."""
        if self._observation is not None and _node_id(item.nodeid) == self._observe_node:
            # Observed before any intervention, so a restore at the same node cannot hide a change.
            self._emit("observation", node=_node_id(item.nodeid), **self._observation.compare())
            self._observation = None
        spec = self._intervention
        if (
            spec is None
            or spec["mode"] not in _BOUNDARY_MODES
            or _node_id(item.nodeid) != spec["node"]
        ):
            return
        name = spec["name"]
        state = self._snapshot if spec["mode"] == "restore" else _read_state(spec["state_path"])
        if spec["kind"] == "env":
            before = _env_state(name)
            if state is None:  # pragma: no cover - a restore always has its snapshot
                raise RuntimeError("ow-recorder: no state to apply")
            _apply_env(name, state)
            changed = before != state
        else:
            # Anything unresolvable or not plain data is left alone and recorded as nothing:
            # without an intervention event the controller treats the trial as invalid.
            target = _resolve(name)
            if state is None or target is None or not _is_json_state(state):
                return
            # Copy the current state first: restoring in place changes the very object read.
            kind, current = _read_attr(*target)
            previous = None if kind == "unrepresentable" else _attr_state_of(kind, current)
            if not _apply_attr(target[0], target[1], state):
                return
            changed = previous != state
        # Only whether the state changed is recorded; the value never leaves the guest.
        self._emit(
            "intervention",
            mode=spec["mode"],
            kind=spec["kind"],
            name=name,
            node=_node_id(item.nodeid),
            changed=changed,
        )

    def pytest_runtest_logreport(self, report: "pytest.TestReport") -> None:
        """Capture the key's state once the donor node's teardown has finished."""
        spec = self._intervention
        if spec is None or spec["mode"] != "capture":
            return
        if _node_id(report.nodeid) != spec["node"] or report.when != "teardown":
            return
        name = spec["name"]
        state = _env_state(name) if spec["kind"] == "env" else _attr_state(name)
        if state is None:
            return  # nothing writable was captured, so the donor counts as invalid
        _write_state(spec["state_path"], state)
        self._emit(
            "intervention",
            mode="capture",
            kind=spec["kind"],
            name=spec["name"],
            node=_node_id(report.nodeid),
            changed=state != self._snapshot,
        )

    def pytest_collection_finish(self, session: "pytest.Session") -> None:
        """Snapshot attributes once collection has imported the project's modules."""
        if self._observe_node is not None:
            self._observation = _Observation(self._root)
        spec = self._intervention
        if spec is None or spec["kind"] != "attr" or spec["mode"] not in ("restore", "capture"):
            return
        self._snapshot = _attr_state(spec["name"])

    def pytest_collectreport(self, report: "pytest.CollectReport") -> None:
        if report.failed:
            self._emit("collect_error", nodeid=_node_id(report.nodeid))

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
        by_id = {_node_id(item.nodeid): item for item in items}
        missing = [nodeid for nodeid in requested if nodeid not in by_id]
        duplicates = sorted({nodeid for nodeid in requested if requested.count(nodeid) > 1})
        if missing or duplicates or not requested:
            items[:] = []
            self._emit_collection(collected, requested, items, missing, duplicates)
            session.exitstatus = 4  # what pytest before 3.9 reports to pytest_sessionfinish
            _refuse("requested order cannot be run exactly")

        wanted = set(requested)
        deselected = [item for item in items if _node_id(item.nodeid) not in wanted]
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
            selected=[_node_id(item.nodeid) for item in items],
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
            nodeid=_node_id(report.nodeid),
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
        _refuse("invalid intervention spec")
    mode, name, kind = spec.get("mode"), spec.get("name"), spec.get("kind")
    valid = (
        mode in _MODES
        and isinstance(name, str)
        and (
            (kind == "env" and _ENV_NAME.fullmatch(name) is not None)
            or (
                kind == "attr"
                and len(name) <= _MAX_ATTR_NAME
                and _ATTR_NAME.fullmatch(name) is not None
            )
        )
        and isinstance(spec.get("node"), str)
        and (mode == "restore" or isinstance(spec.get("state_path"), str))
    )
    if not valid:
        _refuse("invalid intervention spec")
    return spec


def _read_observe(path: Optional[str]) -> Optional[str]:
    """The node before whose setup attributes are compared; an invalid spec stops the run."""
    if not path:
        return None
    with open(path, encoding="utf-8") as handle:
        spec = json.load(handle)
    node = spec.get("node") if isinstance(spec, dict) else None
    if not isinstance(node, str) or not node or set(spec) != {"node"}:
        _refuse("invalid observe spec")
    return node


class _Observation:
    """Which project attributes changed between collection and a node's setup (ADR 0020).

    The snapshot holds attribute names and digests of their values, never the values or a
    reference to any project object, so it cannot keep an object alive or change what a test
    sees. Digests stay in the guest: only names and counts are emitted, because a digest of
    a flag or a small number gives its value away.
    """

    def __init__(self, root: str) -> None:
        started = time.perf_counter()
        self._root = root
        self._seen = set(sys.modules)
        modules = _project_modules(root)
        self._modules = set(name for name, _module in modules)
        self._digests: List[Tuple[str, str]] = []
        self._skipped = 0
        self._truncated = False
        owners: Dict[int, Tuple[Any, str, str]] = {}
        for module_name, module in modules:
            namespace = _instance_dict(module) or {}
            for binding in _plain_names(namespace):
                value = namespace[binding]
                home = _home_module(value, self._modules)
                if home is None:
                    self._record(module_name + ":" + binding, module, binding, value)
                    continue
                # A class or object bound in several modules is observed once: under its binding
                # in the module that defines it, else under the first binding in sorted order.
                kept = owners.get(id(value))
                if kept is None or (kept[1] != home and module_name == home):
                    owners[id(value)] = (value, module_name, binding)
        for owner, module_name, binding in sorted(owners.values(), key=lambda e: e[1:]):
            is_class = issubclass(type(owner), type)
            namespace = _class_dict(owner) if is_class else (_instance_dict(owner) or {})
            for attr in _plain_names(namespace):
                name = "{}:{}.{}".format(module_name, binding, attr)
                self._record(name, owner, attr, namespace[attr])
        self._snapshot_s = time.perf_counter() - started

    def _record(self, name: str, owner: Any, attr: str, value: Any) -> None:
        if len(name) > _MAX_ATTR_NAME or _ATTR_NAME.fullmatch(name) is None:
            return
        digest = _digest(owner, attr)
        if digest in (_GONE, _UNREPRESENTABLE):
            if not _is_machinery(value):
                self._skipped += 1
            return
        if len(self._digests) >= _MAX_OBSERVED:
            self._truncated = True
            return
        self._digests.append((name, digest))

    def compare(self) -> Dict[str, Any]:
        """The event's fields: changed names, sorted, without credential-like ones.

        An attribute whose module left ``sys.modules``, or whose owner is no longer bound, is
        counted as unreachable rather than named: no restore in place could reach it.
        """
        started = time.perf_counter()
        changed = []
        withheld = 0
        unreachable = 0
        for name, digest in self._digests:
            target = _resolve(name)
            if target is None:
                unreachable += 1
                continue
            if _digest(*target) == digest:
                continue
            if _looks_like_credential(name):
                withheld += 1
            else:
                changed.append(name)
        changed.sort()
        late = 0
        for module_name, module in list(sys.modules.items()):
            if module_name not in self._seen and _project_file(module, self._root) is not None:
                late += 1
        retained = sys.getsizeof(self._digests) + sum(
            sys.getsizeof(name) + sys.getsizeof(digest) for name, digest in self._digests
        )
        return {
            "changed": changed[:_MAX_REPORTED],
            "report_truncated": len(changed) > _MAX_REPORTED,
            "observed": len(self._digests),
            "snapshot_truncated": self._truncated,
            "skipped": self._skipped,
            "withheld": withheld,
            "unreachable": unreachable,
            "late_modules": late,
            "snapshot_s": round(self._snapshot_s, 6),
            "compare_s": round(time.perf_counter() - started, 6),
            "retained_bytes": retained,
        }


def _project_modules(root: str) -> "List[Tuple[str, ModuleType]]":
    """Imported modules whose file lies in the project, sorted by name; never the recorder."""
    found = []
    for name, module in list(sys.modules.items()):
        if name == __name__ or type(name) is not str or _ATTR_NAME.fullmatch(name + ":x") is None:
            continue
        if _project_file(module, root) is not None:
            found.append((name, module))
    return sorted(found, key=lambda pair: pair[0])


def _project_file(module: Any, root: str) -> Optional[str]:
    """The module's file relative to the project, or None outside it or in installed packages."""
    if module is None or not issubclass(type(module), ModuleType):
        return None
    namespace = _instance_dict(module)
    path = namespace.get("__file__") if namespace is not None else None
    if type(path) is not str:
        return None
    relative = os.path.relpath(os.path.realpath(path), root)
    parts = relative.split(os.sep)
    if parts[0] == os.pardir or any(part in _THIRD_PARTY_DIRS for part in parts):
        return None
    return relative


def _instance_dict(obj: Any) -> Optional[Dict[str, Any]]:
    """An object's own ``__dict__``, read the way ``inspect.getattr_static`` reads it."""
    try:
        found = object.__getattribute__(obj, "__dict__")
    except Exception:
        return None
    return found if type(found) is dict else None


def _class_dict(cls: type) -> Any:
    """A class's own namespace, without running a metaclass's ``__getattribute__``."""
    try:
        return _TYPE_DICT.__get__(cls)
    except Exception:
        return {}


def _plain_names(namespace: Any) -> List[str]:
    """String keys that are not dunder names, sorted."""
    return sorted(
        key
        for key in list(namespace.keys())
        if type(key) is str and not (key.startswith("__") and key.endswith("__"))
    )


def _home_module(value: Any, modules: Set[str]) -> Optional[str]:
    """The project module defining ``value``'s class, or ``value`` itself if it is a class.

    Only such classes and their instances are looked into one level further. Every lookup is
    static: ``type()`` and the classes' own namespaces, never ``isinstance`` or ``__class__``.
    """
    is_class = issubclass(type(value), type)
    cls = value if is_class else type(value)
    home = _class_dict(cls).get("__module__")
    if type(home) is not str or home not in modules:
        return None
    if not is_class and _instance_dict(value) is None:
        return None
    return home


def _digest(owner: Any, attr: str) -> str:
    """A digest of the attribute's value, kept in the guest; or why there is none."""
    value = inspect.getattr_static(owner, attr, _MISSING)
    if value is _MISSING:
        return _GONE
    text = _json_text(value, sort_keys=True)
    if text is None:
        return _UNREPRESENTABLE
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_machinery(value: Any) -> bool:
    """Modules, callables and descriptors: code, not state, so not counted as skipped."""
    kind = type(value)
    return (
        issubclass(kind, ModuleType)
        or kind in (property, staticmethod, classmethod)
        or callable(value)
    )


def _looks_like_credential(name: str) -> bool:
    """The controller's rule: any part of the dotted name contains a credential hint."""
    return any(
        hint in part.upper() for part in re.split(r"[.:]", name) for hint in _CREDENTIAL_HINTS
    )


def _env_state(name: str) -> Dict[str, Any]:
    value = os.environ.get(name)
    return {"present": value is not None, "value": value}


def _apply_env(name: str, state: Dict[str, Any]) -> None:
    if state.get("present"):
        os.environ[name] = str(state["value"])
    else:
        os.environ.pop(name, None)


def _resolve(name: str) -> "Optional[Tuple[Any, str]]":
    """The object holding an attribute handle's attribute, and the attribute's name.

    The module must already be imported: the recorder never imports one, because an early
    import can change the behaviour under test. Every step is a static lookup, so no
    property, descriptor or ``__getattr__`` runs.
    """
    module_name, qualname = name.split(":", 1)
    owner = sys.modules.get(module_name)
    if owner is None:
        return None
    parts = qualname.split(".")
    for part in parts[:-1]:
        owner = inspect.getattr_static(owner, part, _MISSING)
        if owner is _MISSING:
            return None
    return owner, parts[-1]


def _read_attr(owner: Any, attr: str) -> "Tuple[str, Any]":
    """``("ok", value)``, ``("missing", None)``, or ``("unrepresentable", None)``."""
    value = inspect.getattr_static(owner, attr, _MISSING)
    if value is _MISSING:
        return "missing", None
    if _json_text(value, sort_keys=False) is None:
        return "unrepresentable", None
    return "ok", value


def _attr_state_of(kind: str, value: Any) -> Dict[str, Any]:
    if kind == "missing":
        return {"present": False, "value": None}
    return {"present": True, "value": copy.deepcopy(value)}


def _attr_state(name: str) -> "Optional[Dict[str, Any]]":
    """A detached copy of an attribute's state, or None when it cannot be read as plain data."""
    target = _resolve(name)
    if target is None:
        return None
    kind, value = _read_attr(*target)
    if kind == "unrepresentable":
        return None
    return _attr_state_of(kind, value)


def _apply_attr(owner: Any, attr: str, state: Dict[str, Any]) -> bool:
    """Put ``state`` back in place, so every name bound to the object sees it (ADR 0011)."""
    current = inspect.getattr_static(owner, attr, _MISSING)
    try:
        if not state["present"]:
            if current is not _MISSING:
                delattr(owner, attr)
            return True
        value = copy.deepcopy(state["value"])
        if type(current) is dict and type(value) is dict:
            current.clear()
            current.update(value)
        elif type(current) is list and type(value) is list:
            current[:] = value
        else:
            setattr(owner, attr, value)
    except (AttributeError, TypeError):
        return False
    return True


def _is_json_state(state: Dict[str, Any]) -> bool:
    return isinstance(state.get("present"), bool) and _is_json_data(state.get("value"), 0)


def _is_json_data(value: Any, depth: int) -> bool:
    """Plain JSON data of exact builtin types, so a JSON round trip gives the same value back."""
    if depth > _MAX_DEPTH:
        return False
    kind = type(value)
    if value is None or kind in (bool, int, str):
        return True
    if kind is float:
        return value == value and value not in (float("inf"), float("-inf"))
    if kind is list:
        return all(_is_json_data(item, depth + 1) for item in value)
    if kind is dict:
        return all(
            type(key) is str and _is_json_data(item, depth + 1) for key, item in value.items()
        )
    return False


def _json_text(value: Any, sort_keys: bool) -> Optional[str]:
    """``value`` as JSON of at most 64 KiB, or None; bounded in time, and it never raises.

    The walk stops at the first value that is not plain data, or once the structure holds
    more values than 64 KiB of JSON can, so a huge list costs no more than a small one. A
    number too long to print (Python 3.11 refuses past 4,300 digits) is refused, not raised.
    """
    stack = [(value, 0)]
    nodes = 0
    while stack:
        item, depth = stack.pop()
        nodes += 1
        kind = type(item)
        if nodes > _MAX_NODES or depth > _MAX_DEPTH:
            return None
        if item is None or kind is bool:
            continue
        if kind is int:
            if item.bit_length() > _MAX_VALUE_BYTES * 4:
                return None
        elif kind is str:
            if len(item) > _MAX_VALUE_BYTES:
                return None
        elif kind is float:
            if item != item or item in (float("inf"), float("-inf")):
                return None
        elif kind is list or kind is dict:
            if len(item) > _MAX_NODES - nodes:
                return None
            if kind is list:
                stack.extend((member, depth + 1) for member in item)
            else:
                for key, member in item.items():
                    if type(key) is not str:
                        return None
                    stack.append((member, depth + 1))
        else:
            return None
    try:
        text = json.dumps(value, sort_keys=sort_keys)
    except (ValueError, TypeError, RecursionError, OverflowError):
        return None
    return text if len(text) <= _MAX_VALUE_BYTES else None


def _write_state(path: str, state: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(state, handle)


def _read_state(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        state = json.load(handle)
    if not isinstance(state, dict) or not isinstance(state.get("present"), bool):
        raise ValueError("ow-recorder: invalid state file")
    return state


def _pytest_before(major: int, minor: int) -> bool:
    """3.5 brought ``--rootdir``, 3.9 ``pytest.exit``'s ``returncode`` and 4.0 today's node IDs."""
    first, second = pytest.__version__.split(".")[:2]
    return (int(first), int(second)) < (major, minor)


def _refuse(message: str) -> "NoReturn":
    """End the run before any test, with pytest's usage-error status, 4."""
    if _pytest_before(3, 9):
        raise pytest.UsageError("ow-recorder: " + message)
    pytest.exit("ow-recorder: " + message, returncode=4)


def _node_id(nodeid: str) -> str:
    """The name pytest 4.0 and later give a test: older ones put ``::()`` after each class.

    Older versions accept this name on their command line too. Parameters are left as they are.
    """
    if not _pytest_before(4, 0):
        return nodeid
    test, bracket, parameters = nodeid.partition("[")
    return test.replace("::()", "") + bracket + parameters


def _set_rootdir(config: Any, path: str) -> None:
    """Do what pytest 3.5 does with ``--rootdir``: keep the ini file it found, replace the root."""
    if not os.path.isdir(path):
        raise pytest.UsageError("--rootdir is not a directory: " + path)
    config.rootdir = type(config.rootdir)(path)


def _project_root(config: "pytest.Config") -> str:
    root = getattr(config, "rootpath", None)  # pytest >= 6.1
    if root is None:
        root = getattr(config, "rootdir")  # noqa: B009 - only older pytest has this
    return os.path.realpath(str(root))


def _without_own_options(argv: List[str]) -> List[str]:
    """``argv`` without ``-p ow_recorder`` and the ``--ow-`` options, each as one word or two."""
    kept: List[str] = []
    words = iter(argv)
    for word in words:
        if word == "-p":
            name = next(words, None)
            if name != __name__:
                kept.extend([word] if name is None else [word, name])
        elif word.startswith("--ow-"):
            if "=" not in word:
                next(words, None)
        elif word != "-p" + __name__:
            kept.append(word)
    return kept


def _source_roots(root: str) -> List[str]:
    """Project directories, besides the root, that the interpreter started with on its path.

    A replay does not install the project, so it needs these to import what the run imported.
    The recorder's own directory and an interpreter or virtualenv kept inside the project are
    not the project's source.
    """
    here = os.path.dirname(os.path.realpath(__file__))
    prefixes = {os.path.realpath(prefix) for prefix in (sys.prefix, sys.base_prefix)}
    skipped = [here] + [prefix for prefix in prefixes if _inside(prefix, root)]
    found: List[str] = []
    for entry in _STARTING_PATH:
        path = os.path.realpath(entry)
        if not os.path.isdir(path) or not _inside(path, root):
            continue
        if any(path == skip or _inside(path, skip) for skip in skipped):
            continue
        parts = os.path.relpath(path, root).split(os.sep)
        name = "/".join(parts)
        if name not in found and not any(part in _THIRD_PARTY_DIRS for part in parts):
            found.append(name)
    return found


def _own_distributions(root: str) -> List[str]:
    """The project's own packages that the run saw as installed, each ``NAME==VERSION``.

    An installer notes in ``direct_url.json`` the directory it installed from. An older editable
    install leaves an ``.egg-info`` folder in the checkout instead. As for the interpreter, the
    first one on the path wins.
    """
    found: Dict[str, str] = {}
    for entry in _STARTING_PATH:
        path = os.path.realpath(entry)
        try:
            names = sorted(os.listdir(path))
        except OSError:
            continue
        own = path == root or _inside(path, root)
        for name in names:
            folder = os.path.join(path, name)
            if name.endswith(".dist-info") and _installed_from(folder, root):
                stated = _name_and_version(os.path.join(folder, "METADATA"))
            elif own and name.endswith(".egg-info"):
                stated = _name_and_version(os.path.join(folder, "PKG-INFO"))
            else:
                continue
            if stated is not None:
                found.setdefault(re.sub(r"[-_.]+", "-", stated.split("==")[0]).lower(), stated)
    return list(found.values())


def _installed_from(dist_info: str, root: str) -> bool:
    """Whether an installer built this distribution from a directory of the project."""
    try:
        with open(os.path.join(dist_info, "direct_url.json"), encoding="utf-8") as handle:
            url = urlsplit(json.load(handle)["url"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    if url.scheme != "file":
        return False
    path = os.path.realpath(unquote(url.path))
    return path == root or _inside(path, root)


def _name_and_version(path: str) -> Optional[str]:
    """``NAME==VERSION`` from a metadata file's headers; nothing when it does not state both."""
    fields: Dict[str, str] = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if not line.strip():
                    break
                key, _, value = line.partition(":")
                fields.setdefault(key.lower(), value.strip())
    except OSError:
        return None
    stated = "{}=={}".format(fields.get("name", ""), fields.get("version", ""))
    return stated if _DISTRIBUTION.fullmatch(stated) else None


def _inside(path: str, directory: str) -> bool:
    """Whether ``path`` is strictly below ``directory``; both are real paths."""
    return path.startswith(directory.rstrip(os.sep) + os.sep)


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
