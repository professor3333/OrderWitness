from pathlib import Path

import pytest

from tests.unit.verdicts import Keys, make_keys


@pytest.fixture
def keys(tmp_path: Path) -> Keys:
    """A fresh verifier key pair: (private, public)."""
    return make_keys(tmp_path / "k")
