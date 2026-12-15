"""Attribute observation (ADR 0020): which project attributes changed before a node, by name."""

import json
from pathlib import Path
from typing import Any

from orderwitness.recorder.events import ObservationEvent, PhaseEvent, parse_events
from tests.integration.recorder.conftest import RecordedRun, RunRecorded

# The polluter changes state only inside a helper module, through setattr and in-place
# writes, which a static reading of the polluter's own body does not follow.
PROJECT = {
    "app/__init__.py": "",
    "app/config.py": """
        __version__ = "1"
        MODE = "default"
        LIMITS = {"retries": 3}
        TAGS = ("a", "b")
        API_TOKEN = "dummy"

        def describe():
            return MODE
    """,
    "app/registry.py": """
        class Registry:
            entries = {"a": 1}


        class Box:
            def __init__(self):
                self.level = 1
                self.items = set()


        box = Box()
    """,
    "app/helpers.py": """
        from app import config, registry

        def change_everything():
            setattr(config, "MODE", "strict")
            config.LIMITS["retries"] = 0
            registry.Registry.entries["b"] = 2
            registry.box.level = 2
            registry.box.items.add("rotated")
            config.TAGS = ("rotated",)
            config.API_TOKEN = "rotated"
            config.__version__ = "2"
    """,
    "test_app.py": """
        from app import config, helpers

        def test_polluter():
            helpers.change_everything()

        def test_unrelated():
            assert True

        def test_victim():
            assert config.MODE == "default"
    """,
}
POLLUTER = "test_app.py::test_polluter"
UNRELATED = "test_app.py::test_unrelated"
VICTIM = "test_app.py::test_victim"
CHANGED = [
    "app.config:LIMITS",
    "app.config:MODE",
    "app.registry:Registry.entries",
    "app.registry:box.level",
]
FIELDS = {
    "event",
    "seq",
    "node",
    "changed",
    "report_truncated",
    "observed",
    "snapshot_truncated",
    "skipped",
    "withheld",
    "unreachable",
    "late_modules",
    "snapshot_s",
    "compare_s",
    "retained_bytes",
}


def run_observed(
    run_recorded: RunRecorded,
    tmp_path: Path,
    files: dict[str, str],
    order: list[str],
    observe: Any,
    *extra: str,
) -> RecordedRun:
    (tmp_path / "events.jsonl").unlink(missing_ok=True)  # the recorder appends to its stream
    order_file = tmp_path / "order.txt"
    order_file.write_text("".join(f"{nodeid}\n" for nodeid in order))
    args = [f"--ow-order={order_file}", *extra]
    if observe is not None:
        spec = tmp_path / "observe.json"
        spec.write_text(json.dumps(observe if isinstance(observe, dict) else {"node": observe}))
        args.append(f"--ow-observe={spec}")
    return run_recorded(files, *args)


def observation(run: RecordedRun) -> ObservationEvent:
    events = [e for e in parse_events(run.raw) if isinstance(e, ObservationEvent)]
    assert len(events) == 1, run.output
    return events[0]


def test_reports_the_attributes_a_helper_changed_by_name_only(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    run = run_observed(run_recorded, tmp_path, PROJECT, [POLLUTER, VICTIM], VICTIM)

    event = observation(run)
    assert event.node == VICTIM
    assert list(event.changed) == CHANGED
    assert [str(handle) for handle in event.handles] == [f"attr:{name}" for name in CHANGED]
    assert event.observed == 5  # API_TOKEN, LIMITS, MODE, Registry.entries, box.level
    assert event.skipped == 2  # the tuple TAGS and the set box.items: not plain data
    assert event.withheld == 1  # API_TOKEN changed, and its name never leaves the guest
    assert (event.late_modules, event.report_truncated, event.snapshot_truncated) == (
        0,
        False,
        False,
    )
    assert set(run.of_type("observation")[0]) == FIELDS
    for value in (b"rotated", b"strict", b"TOKEN"):
        assert value not in run.raw


def test_the_observation_comes_after_the_polluter_and_before_the_victim(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    run = run_observed(run_recorded, tmp_path, PROJECT, [POLLUTER, VICTIM], VICTIM)

    kinds = [
        (e["event"], e.get("nodeid") or e.get("node"), e.get("when"))
        for e in run.events
        if e["event"] in ("phase", "observation")
    ]
    assert kinds.index(("phase", POLLUTER, "teardown")) < kinds.index(("observation", VICTIM, None))
    assert kinds.index(("observation", VICTIM, None)) < kinds.index(("phase", VICTIM, "setup"))


def test_nothing_is_reported_when_nothing_changed(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    run = run_observed(run_recorded, tmp_path, PROJECT, [UNRELATED, VICTIM], VICTIM)

    event = observation(run)
    assert event.changed == ()
    assert event.withheld == 0


def test_only_the_named_node_is_observed(run_recorded: RunRecorded, tmp_path: Path) -> None:
    order = [POLLUTER, UNRELATED, VICTIM]
    run = run_observed(run_recorded, tmp_path, PROJECT, order, UNRELATED)

    event = observation(run)
    assert event.node == UNRELATED
    assert list(event.changed) == CHANGED


def test_without_the_option_nothing_is_observed(run_recorded: RunRecorded, tmp_path: Path) -> None:
    run = run_observed(run_recorded, tmp_path, PROJECT, [POLLUTER, VICTIM], None)

    assert run.of_type("observation") == []


def test_observing_does_not_change_the_outcome(run_recorded: RunRecorded, tmp_path: Path) -> None:
    def victim_call(run: RecordedRun) -> tuple[str, object]:
        calls = [
            e
            for e in parse_events(run.raw)
            if isinstance(e, PhaseEvent) and e.nodeid == VICTIM and e.when == "call"
        ]
        return calls[0].outcome, calls[0].signature

    plain = run_observed(run_recorded, tmp_path, PROJECT, [POLLUTER, VICTIM], None)
    observed = run_observed(run_recorded, tmp_path, PROJECT, [POLLUTER, VICTIM], VICTIM)

    assert victim_call(plain)[0] == "failed"
    assert victim_call(observed) == victim_call(plain)


def test_a_restore_at_the_same_node_is_applied_after_the_observation(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    spec = tmp_path / "intervention.json"
    restore = {"mode": "restore", "kind": "attr", "name": "app.config:MODE", "node": VICTIM}
    spec.write_text(json.dumps(restore))
    order = [POLLUTER, VICTIM]
    run = run_observed(run_recorded, tmp_path, PROJECT, order, VICTIM, f"--ow-intervention={spec}")

    assert "app.config:MODE" in observation(run).changed
    assert run.returncode == 0, run.output


# pyMeterBus's shape: a class created by a factory, so its name is not its binding, set up
# in one module and imported into two more.
METER = {
    "meter/__init__.py": "from .globals import g\n",
    "meter/globals.py": """
        import collections

        g = collections.namedtuple("Globals", "")
        g.debug = False
    """,
    "meter/serial.py": """
        from .globals import g

        def enable():
            g.debug = True
    """,
    "test_meter.py": """
        from meter import g, serial

        def test_polluter():
            serial.enable()

        def test_victim():
            assert g.debug is False
    """,
}


def test_a_class_bound_in_several_modules_is_named_from_the_module_defining_it(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    order = ["test_meter.py::test_polluter", "test_meter.py::test_victim"]
    run = run_observed(run_recorded, tmp_path, METER, order, "test_meter.py::test_victim")

    assert observation(run).changed == ("meter.globals:g.debug",)


LATE = {
    "late.py": "FLAG = False\n",
    "test_late.py": """
        def test_polluter():
            import late
            late.FLAG = True

        def test_victim():
            assert True
    """,
}


def test_a_module_imported_after_collection_is_counted_not_observed(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    order = ["test_late.py::test_polluter", "test_late.py::test_victim"]
    run = run_observed(run_recorded, tmp_path, LATE, order, "test_late.py::test_victim")

    event = observation(run)
    assert event.changed == ()
    assert event.late_modules == 1


def test_the_caps_cut_the_snapshot_and_the_report_short_and_say_so(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    big = "".join(f"V{index:04d} = {index}\n" for index in range(5000))
    files = {
        "big.py": big,
        "test_big.py": """
            import big

            def test_polluter():
                for index in range(70):
                    setattr(big, "V%04d" % index, -1)

            def test_victim():
                assert True
        """,
    }
    order = ["test_big.py::test_polluter", "test_big.py::test_victim"]
    run = run_observed(run_recorded, tmp_path, files, order, "test_big.py::test_victim")

    event = observation(run)
    assert (event.observed, event.snapshot_truncated) == (4096, True)
    assert list(event.changed) == [f"big:V{index:04d}" for index in range(64)]
    assert event.report_truncated is True


def test_an_invalid_observe_spec_stops_the_run(run_recorded: RunRecorded, tmp_path: Path) -> None:
    for spec in ({"node": 3}, {"node": VICTIM, "extra": True}, {"node": ""}):
        run = run_observed(run_recorded, tmp_path, PROJECT, [POLLUTER, VICTIM], spec)
        assert run.returncode == 4, (spec, run.output)
        assert run.of_type("phase") == []


def test_values_too_large_or_too_long_to_print_are_skipped_quickly(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    files = {
        "store.py": """
            HUGE = 10 ** 70000
            LONG = list(range(2000000))
            def _nest(depth):
                value = 0
                for _ in range(depth):
                    value = [value]
                return value

            DEEP = _nest(40)
            SMALL = 1
        """,
        "test_store.py": """
            import store

            def test_polluter():
                store.SMALL = 2

            def test_victim():
                assert True
        """,
    }
    order = ["test_store.py::test_polluter", "test_store.py::test_victim"]
    run = run_observed(run_recorded, tmp_path, files, order, "test_store.py::test_victim")

    event = observation(run)
    assert event.changed == ("store:SMALL",)
    assert (event.observed, event.skipped) == (1, 3)
    assert event.snapshot_s < 1.0


UNLOADED = {
    "gone.py": 'FLAG = 1\nNAMES = {"a": 1}\n',
    "kept.py": "FLAG = 1\n",
    "test_gone.py": """
        import sys

        import gone
        import kept

        def test_polluter():
            gone.FLAG = 2
            kept.FLAG = 2
            sys.modules.pop("gone")

        def test_victim():
            assert True
    """,
}


def test_attributes_of_a_module_dropped_from_sys_modules_are_counted_not_named(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    order = ["test_gone.py::test_polluter", "test_gone.py::test_victim"]
    run = run_observed(run_recorded, tmp_path, UNLOADED, order, "test_gone.py::test_victim")

    event = observation(run)
    assert event.changed == ("kept:FLAG",)
    assert event.unreachable == 2
