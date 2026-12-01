from pathlib import Path

import pytest

from tests.integration.recorder.conftest import RecordedRun, RunRecorded

THREE = {
    "test_one.py": """
        def test_a():
            pass

        def test_b():
            pass
    """,
    "test_two.py": """
        import pytest

        @pytest.mark.parametrize("word", ["x y", "z"])
        def test_c(word):
            pass
    """,
}
A, B = "test_one.py::test_a", "test_one.py::test_b"
C_SPACE, C_Z = "test_two.py::test_c[x y]", "test_two.py::test_c[z]"


@pytest.fixture
def order_file(tmp_path: Path) -> Path:
    return tmp_path / "order.txt"


def run_in_order(run_recorded: RunRecorded, order_file: Path, *nodeids: str) -> RecordedRun:
    order_file.write_text("".join(f"{nodeid}\n" for nodeid in nodeids))
    return run_recorded(THREE, f"--ow-order={order_file}")


def executed(run: RecordedRun) -> list[str]:
    return [e["nodeid"] for e in run.of_type("phase") if e["when"] == "setup"]


def test_without_an_order_the_natural_order_is_recorded(run_recorded: RunRecorded) -> None:
    run = run_recorded(THREE)
    (collection,) = run.of_type("collection")
    assert collection["requested"] is None
    assert collection["selected"] == [A, B, C_SPACE, C_Z]
    assert collection["collected"] == 4


def test_requested_order_is_enforced_across_modules(
    run_recorded: RunRecorded, order_file: Path
) -> None:
    run = run_in_order(run_recorded, order_file, C_Z, A, C_SPACE)
    assert run.returncode == 0
    assert executed(run) == [C_Z, A, C_SPACE]
    (collection,) = run.of_type("collection")
    assert collection["requested"] == [C_Z, A, C_SPACE]
    assert collection["selected"] == [C_Z, A, C_SPACE]
    assert collection["missing"] == []


def test_requested_order_wins_over_other_reordering_plugins(
    run_recorded: RunRecorded, order_file: Path
) -> None:
    reverse = "def pytest_collection_modifyitems(items):\n    items.reverse()\n"
    order_file.write_text(f"{A}\n{B}\n")
    run = run_recorded(THREE | {"conftest.py": reverse}, f"--ow-order={order_file}")
    assert executed(run) == [A, B]


@pytest.mark.parametrize(
    ("nodeids", "missing", "duplicates"),
    [
        ((A, "test_one.py::test_gone"), ["test_one.py::test_gone"], []),
        ((A, B, A), [], [A]),
        ((), [], []),
    ],
)
def test_drift_stops_the_run_before_any_test_executes(
    run_recorded: RunRecorded,
    order_file: Path,
    nodeids: tuple[str, ...],
    missing: list[str],
    duplicates: list[str],
) -> None:
    run = run_in_order(run_recorded, order_file, *nodeids)
    assert run.returncode == 4
    assert executed(run) == []
    (collection,) = run.of_type("collection")
    assert collection["missing"] == missing
    assert collection["duplicates"] == duplicates
    assert collection["selected"] == []
    assert run.events[-1]["event"] == "session_finish"
    assert run.events[-1]["exitstatus"] == 4


def test_collection_errors_are_recorded(run_recorded: RunRecorded) -> None:
    run = run_recorded({"test_broken.py": "import module_that_does_not_exist\n"})
    assert run.returncode == 2
    assert [e["nodeid"] for e in run.of_type("collect_error")] == ["test_broken.py"]
    assert executed(run) == []
