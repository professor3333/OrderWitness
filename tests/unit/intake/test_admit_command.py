"""`ow investigate --delivery`: what it replaces and needs, checked before anything runs."""

from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.ledger.store import Ledger
from tests.unit.intake.test_admit import profiles
from tests.unit.ledger.test_deliveries import FIRST


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    path = tmp_path / "intake.db"
    with Ledger.open(path):
        pass
    return path


@pytest.fixture
def approved(tmp_path: Path) -> Path:
    path = tmp_path / "profiles.json"
    path.write_text(profiles().model_dump_json())
    return path


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ([], "give --project and --incident, or --delivery with --profiles"),
        ([f"--delivery={FIRST}"], "--delivery needs --profiles"),
        (
            [f"--delivery={FIRST}", "--project=p", "--container=image"],
            "--delivery replaces --project, --container",
        ),
        ([f"--delivery={FIRST}", "--incident=i.json"], "--delivery replaces --incident"),
        ([f"--delivery={FIRST}", "--profiles=missing.json"], "the profiles missing.json cannot"),
    ],
)
def test_options_that_cannot_go_together_are_refused(
    ledger: Path, capsys: pytest.CaptureFixture[str], extra: list[str], message: str
) -> None:
    assert main(["investigate", f"--ledger={ledger}", *extra]) == 2
    assert message in capsys.readouterr().err


def test_a_delivery_that_is_not_admitted_runs_nothing(
    ledger: Path, approved: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["investigate", f"--ledger={ledger}", f"--delivery={FIRST}", f"--profiles={approved}"]
    assert main(args) == 2
    err = capsys.readouterr().err
    assert f"delivery {FIRST} is not admitted: the ledger recorded no failed run" in err
    with Ledger.read(ledger) as reading:
        assert reading.runs() == ()
