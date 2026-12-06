from pathlib import Path

from orderwitness.models import Outcome
from orderwitness.sandbox import LocalRunner
from orderwitness.tree import tree_digest
from tests.conftest import GuestInterpreter
from tests.integration.conftest import WRITER_NODE


def test_a_scratch_copy_lets_tests_write_without_touching_the_source(
    guest: GuestInterpreter, writer: Path
) -> None:
    before = tree_digest(writer)
    receipt = LocalRunner(python=guest.python, scratch_copy=True).run(writer, (WRITER_NODE,))
    assert [p.outcome for p in receipt.phases(WRITER_NODE)] == [Outcome.PASSED] * 3
    assert tree_digest(writer) == before
    assert not (writer / "output.npz").exists()


def test_without_a_scratch_copy_a_read_only_source_makes_the_write_fail(
    guest: GuestInterpreter, writer: Path
) -> None:
    receipt = LocalRunner(python=guest.python).run(writer, (WRITER_NODE,))
    assert Outcome.FAILED in [p.outcome for p in receipt.phases(WRITER_NODE)]
