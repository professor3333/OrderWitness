from pathlib import Path

import pytest

from orderwitness.models import StateHandle
from orderwitness.sandbox import HandleState, Intervention, LocalRunner
from tests.integration.projects import POLLUTER, VICTIM

FLAG = StateHandle.parse("env:OW_FEATURE_FLAG")


def test_restore_rescues_the_victim_after_the_polluter(
    runner: LocalRunner, env_polluter: Path
) -> None:
    receipt = runner.run(env_polluter, [POLLUTER, VICTIM], Intervention("restore", FLAG, VICTIM))
    assert receipt.exit_code == 0
    (event,) = receipt.interventions
    assert (event.mode, event.node, event.changed) == ("restore", VICTIM, True)


def test_captured_donor_state_transfers_into_a_clean_victim(
    runner: LocalRunner, env_polluter: Path
) -> None:
    donor, state = runner.capture(env_polluter, [POLLUTER], FLAG, POLLUTER)
    assert donor.exit_code == 0
    assert state == HandleState(present=True, value="on")
    assert donor.interventions[0].changed is True

    receiver = runner.run(env_polluter, [VICTIM], Intervention("transfer", FLAG, VICTIM, state))
    assert receiver.exit_code == 1
    assert receiver.interventions[0].changed is True


def test_capture_of_a_node_that_never_runs_returns_no_state(
    runner: LocalRunner, env_polluter: Path
) -> None:
    _, state = runner.capture(env_polluter, [VICTIM], FLAG, POLLUTER)
    assert state is None


def test_captured_values_stay_out_of_reprs_and_receipts(
    runner: LocalRunner, env_polluter: Path
) -> None:
    donor, state = runner.capture(env_polluter, [POLLUTER], FLAG, POLLUTER)
    assert state is not None
    assert "on" not in repr(state).replace("HandleState", "")
    assert '"on"' not in donor.model_dump_json()


@pytest.mark.parametrize(
    ("mode", "state"),
    [("transfer", None), ("restore", HandleState(True, "x")), ("capture", HandleState(False))],
)
def test_only_a_transfer_carries_a_state(mode: str, state: HandleState | None) -> None:
    with pytest.raises(ValueError, match="only a transfer"):
        Intervention(mode, FLAG, VICTIM, state)  # type: ignore[arg-type]
