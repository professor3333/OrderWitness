from pathlib import Path

from orderwitness.models import FailureSignature, Outcome, Phase, ProbeResult
from orderwitness.probe.classify import classify
from orderwitness.sandbox import ContainerRunner
from orderwitness.tree import tree_digest
from tests.integration.conftest import WRITER_NODE
from tests.integration.projects import POLLUTER, VICTIM, VICTIM_LOCATION

TARGET = FailureSignature(
    phase=Phase.CALL, exception_type="builtins.AssertionError", location=VICTIM_LOCATION
)


def test_only_a_scratch_copy_lets_a_test_write_and_the_source_stays_unchanged(
    guest_image: str, writer: Path
) -> None:
    before = tree_digest(writer)
    read_only = ContainerRunner(image=guest_image).run(writer, (WRITER_NODE,))
    assert Outcome.FAILED in [p.outcome for p in read_only.phases(WRITER_NODE)]
    scratch = ContainerRunner(image=guest_image, scratch_copy=True).run(writer, (WRITER_NODE,))
    assert [p.outcome for p in scratch.phases(WRITER_NODE)] == [Outcome.PASSED] * 3
    assert tree_digest(writer) == before


def test_a_scratch_copy_keeps_node_ids_and_target_signatures(
    guest_image: str, env_polluter: Path
) -> None:
    pair = (POLLUTER, VICTIM)
    read_only = ContainerRunner(image=guest_image).run(env_polluter, pair)
    scratch = ContainerRunner(image=guest_image, scratch_copy=True).run(env_polluter, pair)
    assert read_only.actual_order == scratch.actual_order == pair
    for receipt in (read_only, scratch):
        observed = classify(receipt, VICTIM, TARGET)
        assert observed.result is ProbeResult.TARGET_FAIL
        assert observed.victim_signature is not None
        assert observed.victim_signature.match_key == TARGET.match_key
