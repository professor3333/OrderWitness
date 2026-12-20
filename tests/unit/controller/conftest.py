"""A ledger on a fake clock, in the directory the job's stores sit beside."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from orderwitness.ledger.store import Ledger
from tests.unit.ledger.helpers import FakeClock


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger.open(tmp_path / "ledger.db", clock=FakeClock()) as opened:
        yield opened
