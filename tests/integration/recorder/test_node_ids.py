"""One name for a test under every pytest: ``Class::method``, never ``Class::()::method``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from orderwitness.sandbox import LocalRunner
from tests.conftest import GuestInterpreter
from tests.integration.recorder.conftest import RunRecorded

IN_CLASSES = """\
import os

import pytest


class TestOuter:
    def test_sets(self):
        os.environ["OW_LEVEL"] = "high"

    @pytest.mark.parametrize("text", ["a::()::b"])
    def test_keeps_its_parameter(self, text):
        assert text

    class TestInner:
        def test_reads(self):
            assert "OW_LEVEL" not in os.environ
"""
SETS = "test_classes.py::TestOuter::test_sets"
PARAMETER = "test_classes.py::TestOuter::test_keeps_its_parameter[a::()::b]"
READS = "test_classes.py::TestOuter::TestInner::test_reads"


def test_methods_are_named_without_the_instance(run_recorded: RunRecorded) -> None:
    run = run_recorded({"test_classes.py": IN_CLASSES})
    (collection,) = run.of_type("collection")
    assert sorted(collection["selected"]) == sorted([SETS, PARAMETER, READS])
    assert {e["nodeid"] for e in run.of_type("phase")} == {SETS, PARAMETER, READS}


def test_an_order_of_methods_runs_exactly(guest: GuestInterpreter, tmp_path: Path) -> None:
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    (tmp_path / "test_classes.py").write_text(IN_CLASSES)
    runner = LocalRunner(python=guest.python)
    receipt = runner.run(tmp_path, [SETS, PARAMETER, READS])
    assert receipt.actual_order == (SETS, PARAMETER, READS)
    assert receipt.exit_code == 1
    assert runner.run(tmp_path, [READS]).exit_code == 0


@pytest.mark.parametrize(
    ("mode", "node", "outcome"), [("restore", READS, "passed"), ("capture", SETS, "failed")]
)
def test_an_intervention_finds_the_method_it_names(
    run_recorded: RunRecorded, tmp_path: Path, mode: str, node: str, outcome: str
) -> None:
    order = tmp_path / "order.txt"
    order.write_text(f"{SETS}\n{READS}\n")
    spec = {"mode": mode, "kind": "env", "name": "OW_LEVEL", "node": node}
    if mode == "capture":
        spec["state_path"] = str(tmp_path / "state.json")
    (tmp_path / "spec.json").write_text(json.dumps(spec))
    run = run_recorded(
        {"test_classes.py": IN_CLASSES},
        f"--ow-order={order}",
        f"--ow-intervention={tmp_path / 'spec.json'}",
    )
    (event,) = run.of_type("intervention")
    assert (event["mode"], event["node"], event["changed"]) == (mode, node, True)
    calls = {e["nodeid"]: e["outcome"] for e in run.of_type("phase") if e["when"] == "call"}
    assert calls[READS] == outcome
