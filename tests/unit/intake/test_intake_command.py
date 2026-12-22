"""`ow intake`: one recorded delivery, judged and stored as the listener would (ADR 0031)."""

import json
import os
import secrets
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.intake.webhook import signature_of
from orderwitness.ledger.records import IntakeCode
from orderwitness.ledger.store import Ledger
from tests.unit.intake.test_webhook import DELIVERY, INSTALLATION, REPOSITORY, SHA, payload


@pytest.fixture
def files(tmp_path: Path) -> dict[str, Path]:
    secret = tmp_path / "secret"
    secret.write_text(secrets.token_hex(32) + "\n")
    os.chmod(secret, 0o600)
    allowlist = tmp_path / "allowlist.json"
    approved = {"id": INSTALLATION, "repository_id": REPOSITORY, "repository": "owner/project"}
    allowlist.write_text(json.dumps({"installations": [approved]}))
    return {"secret": secret, "allowlist": allowlist, "ledger": tmp_path / "runs" / "ledger.db"}


def delivery(
    tmp_path: Path, files: dict[str, Path], body: bytes, *, signed: bool = True
) -> list[str]:
    key = files["secret"].read_text().strip().encode()
    headers = {
        "X-GitHub-Event": "workflow_run",
        "X-GitHub-Delivery": DELIVERY,
        "X-Hub-Signature-256": signature_of(key if signed else b"wrong", body),
    }
    (tmp_path / "body.json").write_bytes(body)
    (tmp_path / "headers.json").write_text(json.dumps(headers))
    return [
        "intake",
        str(tmp_path / "body.json"),
        f"--headers={tmp_path / 'headers.json'}",
        f"--ledger={files['ledger']}",
        f"--secret-file={files['secret']}",
        f"--allowlist={files['allowlist']}",
    ]


def test_a_failed_run_is_recorded_and_the_same_delivery_gets_the_same_answer(
    tmp_path: Path, files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    args = delivery(tmp_path, files, json.dumps(payload()).encode())
    assert main(args) == 0
    out = capsys.readouterr().out
    assert out.splitlines() == [
        f"delivery {DELIVERY}: recorded (202): run 77 failed",
        f"  installation {INSTALLATION}, repository {REPOSITORY}, commit {SHA}, run 77 attempt 1",
    ]
    assert main(args) == 0
    assert ", as first answered: run 77 failed" in capsys.readouterr().out
    with Ledger.read(files["ledger"]) as ledger:
        assert [d.code for d in ledger.deliveries()] == [IntakeCode.RECORDED]


def test_a_forged_delivery_is_refused_and_not_stored(
    tmp_path: Path, files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(delivery(tmp_path, files, b"{}", signed=False)) == 1
    out = capsys.readouterr().out
    assert out == (
        "a delivery: refused, bad_signature (401): the signature does not match the body;"
        " nothing stored\n"
    )
    with Ledger.read(files["ledger"]) as ledger:
        assert ledger.deliveries() == ()


def test_a_secret_others_may_read_stops_intake_before_anything_is_read(
    tmp_path: Path, files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    os.chmod(files["secret"], 0o640)
    assert main(delivery(tmp_path, files, b"{}")) == 2
    err = capsys.readouterr().err
    assert "only its owner may read" in err
    assert files["secret"].read_text().strip() not in err
    assert not files["ledger"].exists()


@pytest.mark.parametrize("headers", ['["X-GitHub-Event"]', '{"X-GitHub-Event": 1}', "not json"])
def test_headers_must_be_an_object_of_strings(
    tmp_path: Path, files: dict[str, Path], capsys: pytest.CaptureFixture[str], headers: str
) -> None:
    args = delivery(tmp_path, files, b"{}")
    (tmp_path / "headers.json").write_text(headers)
    assert main(args) == 2
    assert "ow intake:" in capsys.readouterr().err
