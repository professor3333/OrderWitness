import getpass
from pathlib import Path

import pytest

from orderwitness.verifier import cli
from orderwitness.verifier.cli import doctor_checks, main
from orderwitness.verifier.keys import PRIVATE_KEY_FILE, generate_key


@pytest.fixture(autouse=True)
def engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "engine_version", lambda: "29.8.2")


def test_a_private_key_under_the_same_account_fails_only_separation(tmp_path: Path) -> None:
    generate_key(tmp_path / "keys")
    checks = doctor_checks(tmp_path / "keys", getpass.getuser())
    failed = [message for passed, message in checks if passed is False]
    assert len(failed) == 1
    assert "the same account" in failed[0]
    assert any("no other account can read" in m for p, m in checks if p is True)
    assert any("container engine answers" in m for p, m in checks if p is True)


def test_a_missing_or_readable_key_fails(tmp_path: Path) -> None:
    missing = doctor_checks(tmp_path / "none", None)
    assert any(p is False and "ow-verifier init" in m for p, m in missing)
    generate_key(tmp_path / "keys")
    (tmp_path / "keys" / PRIVATE_KEY_FILE).chmod(0o644)
    readable = doctor_checks(tmp_path / "keys", None)
    assert any(p is False and "no other account can read" in m for p, m in readable)
    assert any(p is None and "separation not checked" in m for p, m in readable)


def test_an_unresponsive_engine_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "engine_version", lambda: None)
    generate_key(tmp_path / "keys")
    checks = doctor_checks(tmp_path / "keys", None)
    assert any(p is False and "does not answer" in m for p, m in checks)


def test_the_command_reports_and_exits_by_outcome(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    generate_key(tmp_path / "keys")
    assert main(["doctor", f"--key-dir={tmp_path / 'keys'}"]) == 0
    out = capsys.readouterr().out
    assert "[note] separation not checked" in out
    assert "administrator can still read any file" in out
    assert (
        main(["doctor", f"--key-dir={tmp_path / 'keys'}", f"--controller-user={getpass.getuser()}"])
        == 1
    )
    assert (
        main(["doctor", f"--key-dir={tmp_path / 'keys'}", "--controller-user=no-such-account-ow"])
        == 2
    )
    assert "no such account" in capsys.readouterr().err
