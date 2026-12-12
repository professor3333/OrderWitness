from collections.abc import Iterator
from pathlib import Path

import pytest

from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import FakeClock


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def ledger_path(tmp_path: Path) -> Path:
    return tmp_path / "ledger.db"


@pytest.fixture
def ledger(ledger_path: Path, clock: FakeClock) -> Iterator[Ledger]:
    with Ledger.open(ledger_path, clock=clock) as opened:
        yield opened
