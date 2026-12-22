"""`ow fetch`: every recorded delivery fetched once, an outage stopping with nothing recorded."""

import json
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness import cli
from orderwitness.cli import main
from orderwitness.intake.github import GitHubApp, HttpResponse
from orderwitness.ledger.store import Ledger
from tests.unit.intake.test_fetch import SHA, GitHub
from tests.unit.intake.test_github import write_key
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_deliveries import FIRST, delivery


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> GitHub:
    stand_in = GitHub()
    monkeypatch.setattr(cli, "GitHubApp", partial(GitHubApp, transport=stand_in))
    return stand_in


@pytest.fixture
def argv(tmp_path: Path, key: rsa.RSAPrivateKey) -> list[str]:
    ledger = tmp_path / "ledger.db"
    with Ledger.open(ledger, clock=FakeClock()) as opened:
        opened.record_delivery(delivery(sha=SHA))
    allowlist = tmp_path / "allowlist.json"
    allowlist.write_text(
        json.dumps(
            {"installations": [{"id": 7, "repository_id": 11, "repository": "owner/project"}]}
        )
    )
    return [
        "fetch",
        f"--ledger={ledger}",
        f"--allowlist={allowlist}",
        "--app-client-id=Iv23liExample",
        f"--app-key={write_key(tmp_path / 'app.pem', key)}",
    ]


def test_it_fetches_each_recorded_delivery_once(
    argv: list[str], github: GitHub, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert main(argv) == 0
    first, second = capsys.readouterr().out.splitlines()
    assert first.startswith(f"delivery {FIRST}: captured: ")
    assert second.startswith(f"  incident {tmp_path / 'ledger.db.incidents'}/")
    assert main(argv) == 0
    assert capsys.readouterr().out == (
        "nothing to fetch: every recorded delivery has been fetched\n"
    )
    assert main([*argv, f"--delivery={FIRST}"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == first


def test_an_outage_stops_it_with_nothing_recorded(
    argv: list[str], github: GitHub, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    github.answers["artifacts"] = HttpResponse(503, {}, b"")
    assert main(argv) == 3
    assert "not fetched, GitHub is unavailable" in capsys.readouterr().out
    with Ledger.read(tmp_path / "ledger.db") as ledger:
        assert ledger.fetches() == ()


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (["--delivery=72d3162e-cc78-11e3-81ab-4c9367dc0999"], "recorded no failed run"),
        (["--app-client-id=has space"], "not an App client ID"),
    ],
)
def test_input_it_cannot_use_is_refused(
    argv: list[str], github: GitHub, capsys: pytest.CaptureFixture[str], extra: Any, message: str
) -> None:
    assert main([*argv, *extra]) == 2
    assert message in capsys.readouterr().err
    assert github.asked == []


def test_a_key_others_may_read_is_refused(
    argv: list[str], github: GitHub, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / "app.pem").chmod(0o644)
    assert main(argv) == 2
    assert "only its owner may read" in capsys.readouterr().err
