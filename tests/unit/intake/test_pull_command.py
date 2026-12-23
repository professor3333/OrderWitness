"""`ow pull`: logged deliveries judged as the listener would, with nothing listening (ADR 0042)."""

import json
import os
from functools import partial
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness import cli
from orderwitness.cli import main
from orderwitness.intake.github import GitHubApp
from orderwitness.intake.pull import NOT_SIGNED_BYTES
from orderwitness.ledger.records import IntakeCode
from orderwitness.ledger.store import Ledger
from tests.unit.intake.test_github import write_key
from tests.unit.intake.test_pull import DeliveryLog, Logged, failed_run
from tests.unit.intake.test_webhook import DELIVERY, payload


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def secret(files: dict[str, Path]) -> bytes:
    return files["secret"].read_text().strip().encode()


def args(files: dict[str, Path], tmp_path: Path, key: rsa.RSAPrivateKey) -> list[str]:
    return [
        "pull",
        f"--ledger={files['ledger']}",
        f"--allowlist={files['allowlist']}",
        f"--secret-file={files['secret']}",
        "--app-client-id=Iv23liExample",
        f"--app-key={write_key(tmp_path / 'app.pem', key)}",
    ]


def logging(monkeypatch: pytest.MonkeyPatch, *attempts: Logged) -> DeliveryLog:
    log = DeliveryLog(list(attempts))
    monkeypatch.setattr(cli, "GitHubApp", partial(GitHubApp, transport=log))
    return log


def test_a_logged_failed_run_is_recorded_once(
    files: dict[str, Path],
    tmp_path: Path,
    key: rsa.RSAPrivateKey,
    secret: bytes,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    log = logging(monkeypatch, failed_run(secret, 1))
    assert main(args(files, tmp_path, key)) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"delivery {DELIVERY} (workflow_run): recorded (202): run 77 failed",
        "pulled 1 new delivery from 1 logged attempt; 0 skipped "
        "(stored before, pings or naming no installation)",
    ]
    assert main(args(files, tmp_path, key)) == 0
    assert capsys.readouterr().out.startswith("pulled 0 new deliveries from 1 logged attempt; 1 ")
    assert log.details() == [1]
    with Ledger.read(files["ledger"]) as ledger:
        assert [d.code for d in ledger.deliveries()] == [IntakeCode.RECORDED]


def test_a_payload_that_does_not_carry_its_signature_is_refused_with_status_1(
    files: dict[str, Path],
    tmp_path: Path,
    key: rsa.RSAPrivateKey,
    secret: bytes,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    body = payload()
    logging(monkeypatch, Logged(1, DELIVERY, body, json.dumps(body).encode(), secret))
    assert main(args(files, tmp_path, key)) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[0] == (
        f"delivery {DELIVERY} (workflow_run): refused, bad_signature (401): {NOT_SIGNED_BYTES};"
        " nothing stored"
    )


def test_an_outage_stops_the_pull_with_status_3(
    files: dict[str, Path],
    tmp_path: Path,
    key: rsa.RSAPrivateKey,
    secret: bytes,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    log = logging(monkeypatch, failed_run(secret, 1))
    log.outage_at = 1
    assert main(args(files, tmp_path, key)) == 3
    assert capsys.readouterr().out.startswith("ow pull: stopped, GitHub is unavailable: ")


def test_a_secret_others_may_read_is_refused_before_github_is_asked(
    files: dict[str, Path],
    tmp_path: Path,
    key: rsa.RSAPrivateKey,
    secret: bytes,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    log = logging(monkeypatch, failed_run(secret, 1))
    os.chmod(files["secret"], 0o644)
    assert main(args(files, tmp_path, key)) == 2
    assert "secret" in capsys.readouterr().err
    assert log.paths == []
