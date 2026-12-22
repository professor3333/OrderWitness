"""`ow snapshot`: each captured commit snapshotted once, a missing tree restored if it matches."""

import json
from functools import partial
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness import cli
from orderwitness.cli import main
from orderwitness.intake.github import GitHubApp, HttpResponse
from orderwitness.ledger.records import SnapshotCode
from orderwitness.ledger.store import Ledger
from tests.unit.intake.test_github import write_key
from tests.unit.intake.test_snapshot import PROJECT, SHA, SourceHost, file, remove_tree, tarball
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_deliveries import delivery
from tests.unit.ledger.test_fetches import fetch


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> SourceHost:
    stand_in = SourceHost()
    monkeypatch.setattr(cli, "GitHubApp", partial(GitHubApp, transport=stand_in))
    return stand_in


@pytest.fixture
def argv(tmp_path: Path, key: rsa.RSAPrivateKey) -> list[str]:
    ledger = tmp_path / "ledger.db"
    with Ledger.open(ledger, clock=FakeClock()) as opened:
        opened.record_delivery(delivery(sha=SHA))
        opened.record_fetch(fetch())
    allowlist = tmp_path / "allowlist.json"
    allowlist.write_text(
        json.dumps(
            {"installations": [{"id": 7, "repository_id": 11, "repository": "owner/project"}]}
        )
    )
    return [
        "snapshot",
        f"--ledger={ledger}",
        f"--allowlist={allowlist}",
        "--app-client-id=Iv23liExample",
        f"--app-key={write_key(tmp_path / 'app.pem', key)}",
    ]


def test_it_snapshots_each_captured_commit_once(
    argv: list[str], host: SourceHost, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert main(argv) == 0
    first, second = capsys.readouterr().out.splitlines()
    assert first == f"commit {SHA[:12]} of repository 11: snapshotted: 2 files"
    tree = Path(second.removeprefix("  tree "))
    assert tree.parent == tmp_path / "ledger.db.snapshots"
    assert (tree / "src" / "m.py").is_file()
    assert main(argv) == 0
    assert capsys.readouterr().out == "nothing to snapshot: every captured commit has its tree\n"


def test_a_missing_tree_is_restored_only_if_it_matches(
    argv: list[str], host: SourceHost, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv) == 0
    tree = Path(capsys.readouterr().out.splitlines()[1].removeprefix("  tree "))
    remove_tree(tree)
    assert main(argv) == 0
    assert capsys.readouterr().out.splitlines() == [
        f"commit {SHA[:12]} of repository 11: tree restored, 2 files",
        f"  tree {tree}",
    ]
    remove_tree(tree)
    host.archive = tarball(*PROJECT, file("new.py"))
    assert main(argv) == 1
    assert "tree missing, not restored: the archive now gives tree" in capsys.readouterr().out
    assert not tree.exists()


def test_a_refusal_is_reported_and_tried_again(
    argv: list[str], host: SourceHost, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    host.answers["tarball"] = HttpResponse(404, {}, b"{}")
    assert main(argv) == 0
    assert capsys.readouterr().out == (
        f"commit {SHA[:12]} of repository 11: refused: GitHub answered 404 to the source archive\n"
    )
    del host.answers["tarball"]
    assert main(argv) == 0
    assert ": snapshotted: 2 files" in capsys.readouterr().out
    with Ledger.read(tmp_path / "ledger.db") as ledger:
        assert [s.code for s in ledger.snapshots()] == [
            SnapshotCode.REFUSED,
            SnapshotCode.SNAPSHOTTED,
        ]


def test_an_outage_stops_it_with_nothing_recorded(
    argv: list[str], host: SourceHost, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    host.answers["token"] = HttpResponse(502, {}, b"")
    assert main(argv) == 3
    assert "not snapshotted, GitHub is unavailable" in capsys.readouterr().out
    with Ledger.read(tmp_path / "ledger.db") as ledger:
        assert ledger.snapshots() == ()
