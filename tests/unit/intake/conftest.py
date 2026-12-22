"""Files the intake commands read: a secret only its owner may read, and an allowlist."""

import json
import os
import secrets
from pathlib import Path

import pytest

from tests.unit.intake.test_webhook import INSTALLATION, REPOSITORY


@pytest.fixture
def files(tmp_path: Path) -> dict[str, Path]:
    secret = tmp_path / "secret"
    secret.write_text(secrets.token_hex(32) + "\n")
    os.chmod(secret, 0o600)
    allowlist = tmp_path / "allowlist.json"
    approved = {"id": INSTALLATION, "repository_id": REPOSITORY, "repository": "owner/project"}
    allowlist.write_text(json.dumps({"installations": [approved]}))
    return {"secret": secret, "allowlist": allowlist, "ledger": tmp_path / "runs" / "ledger.db"}
