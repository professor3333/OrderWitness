"""`ow approve-check` and `ow publish-check`: what is printed, recorded and sent."""

import json
from functools import partial
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness import cli
from orderwitness.bundle.manifest import Bundle
from orderwitness.bundle.review import Decision, append_review
from orderwitness.cli import main
from orderwitness.intake.github import GitHubApp
from orderwitness.ledger.store import Ledger
from tests.unit.intake.test_github import write_key
from tests.unit.publish.helpers import github_bundle
from tests.unit.publish.test_publisher import DROPPED, Checks
from tests.unit.verdicts import Keys, make_keys


@pytest.fixture(scope="module")
def app_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> Checks:
    stand_in = Checks()
    monkeypatch.setattr(cli, "GitHubApp", partial(GitHubApp, transport=stand_in))
    return stand_in


@pytest.fixture
def bundle(keys: Keys, tmp_path: Path) -> Bundle:
    made = github_bundle(keys, tmp_path / "finding")
    append_review(made, Decision.ACCEPTED, "reproduced locally")
    return made


def approve_argv(bundle: Bundle, tmp_path: Path, *extra: str) -> list[str]:
    return [
        "approve-check",
        str(bundle.directory),
        f"--public-key={tmp_path / 'k' / 'verifier.pub'}",
        f"--ledger={tmp_path / 'ledger.db'}",
        "--approver=maintainer",
        *extra,
    ]


@pytest.fixture
def publish_argv(bundle: Bundle, tmp_path: Path, app_key: rsa.RSAPrivateKey) -> list[str]:
    allowlist = tmp_path / "allowlist.json"
    allowlist.write_text(
        json.dumps(
            {"installations": [{"id": 7, "repository_id": 11, "repository": "owner/project"}]}
        )
    )
    return [
        "publish-check",
        str(bundle.directory),
        f"--public-key={tmp_path / 'k' / 'verifier.pub'}",
        f"--ledger={tmp_path / 'ledger.db'}",
        f"--allowlist={allowlist}",
        "--app-client-id=Iv23liExample",
        f"--app-key={write_key(tmp_path / 'app.pem', app_key)}",
        "--branch=main",
    ]


def test_approving_shows_what_will_be_posted_and_records_it(
    bundle: Bundle, tmp_path: Path, capsys: pytest.CaptureFixture[str], github: Checks
) -> None:
    assert main(approve_argv(bundle, tmp_path, "--hours=2")) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"check for owner/project at {'a' * 12}: Mechanism supported: env:FEATURE_FLAG"
    assert out[2] == "  what will be posted, with the conclusion neutral:"
    assert out[3].startswith("  | **Advisory.**")
    assert out[-1].startswith("approved by maintainer until ")
    with Ledger.read(tmp_path / "ledger.db") as ledger:
        (approval,) = ledger.approvals()
    assert approval.expires_ms - approval.approved_ms == 2 * 3_600_000
    assert out[1] == f"  digest {approval.check_digest}"
    assert github.asked == []


def test_a_finding_without_an_accepted_decision_is_not_approved(
    keys: Keys, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    unreviewed = github_bundle(keys, tmp_path / "unreviewed")
    assert main(approve_argv(unreviewed, tmp_path)) == 1
    assert capsys.readouterr().out.startswith("not approved: the owner's decision on bundle")


@pytest.mark.parametrize("hours", ["0", "169"])
def test_an_approval_lasts_one_hour_to_a_week(bundle: Bundle, tmp_path: Path, hours: str) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(approve_argv(bundle, tmp_path, f"--hours={hours}"))
    assert stopped.value.code == 2


def test_a_bundle_from_another_verifier_is_rejected(
    bundle: Bundle, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = tmp_path / "other.pub"
    make_keys(tmp_path / "other")
    other.write_bytes((tmp_path / "other" / "verifier.pub").read_bytes())
    argv = approve_argv(bundle, tmp_path)
    argv[2] = f"--public-key={other}"
    assert main(argv) == 2
    assert "bundle rejected" in capsys.readouterr().err


def test_publishing_posts_an_approved_check_once(
    bundle: Bundle,
    tmp_path: Path,
    publish_argv: list[str],
    github: Checks,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(publish_argv) == 1
    assert "not published: no approval of check" in capsys.readouterr().out
    assert main(approve_argv(bundle, tmp_path)) == 0
    capsys.readouterr()
    assert main(publish_argv) == 0
    first, place, url = capsys.readouterr().out.splitlines()
    assert first.endswith(": posted: Mechanism supported: env:FEATURE_FLAG")
    assert place == "  the commit is on branch main"
    assert url == "  https://github.com/Owner/Project/runs/1"
    assert main(publish_argv) == 0
    assert ": already published: " in capsys.readouterr().out
    assert len(github.posts()) == 1


def test_a_commit_its_branch_dropped_is_not_published(
    bundle: Bundle,
    tmp_path: Path,
    publish_argv: list[str],
    github: Checks,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(approve_argv(bundle, tmp_path)) == 0
    capsys.readouterr()
    github.branches = {"main": DROPPED}
    assert main(publish_argv) == 1
    assert capsys.readouterr().out == (
        f"not published: commit {'a' * 12} is no longer on branch main (GitHub compares it as "
        "diverged, 2 ahead). A check is posted only while its commit is on a branch it was "
        "tested on (ADR 0043)\n"
    )
    assert github.posts() == []


def test_without_a_delivery_or_a_branch_nothing_is_asked_of_github(
    bundle: Bundle,
    tmp_path: Path,
    publish_argv: list[str],
    github: Checks,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(approve_argv(bundle, tmp_path)) == 0
    capsys.readouterr()
    assert main([arg for arg in publish_argv if not arg.startswith("--branch")]) == 1
    assert "name it with --branch" in capsys.readouterr().out
    assert github.asked == []


def test_an_outage_while_publishing_stops_with_status_3(
    bundle: Bundle,
    tmp_path: Path,
    publish_argv: list[str],
    github: Checks,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(approve_argv(bundle, tmp_path)) == 0
    github.lose_answer = True
    assert main(publish_argv) == 3
    assert "looks for the check first" in capsys.readouterr().out
    github.lose_answer = False
    assert main(publish_argv) == 0
    assert ": found: " in capsys.readouterr().out
    assert len(github.runs) == 1


def test_status_lists_each_approved_check_and_what_was_posted(
    bundle: Bundle,
    tmp_path: Path,
    publish_argv: list[str],
    github: Checks,
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = ["status", f"--ledger={tmp_path / 'ledger.db'}", "--checks"]
    assert main(approve_argv(bundle, tmp_path)) == 0
    assert main(status) == 0
    capsys.readouterr()
    assert main(approve_argv(bundle, tmp_path, "--hours=1")) == 0
    github.lose_answer = True
    assert main(publish_argv) == 3
    capsys.readouterr()
    assert main(status) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "1 check approved"
    assert lines[1].endswith(f"owner/project at {'a' * 12}")
    assert lines[2].endswith("(ended)")
    assert lines[3].endswith("(in force)")
    assert lines[4].startswith("    dispatched ")
    github.lose_answer = False
    assert main(publish_argv) == 0
    capsys.readouterr()
    assert main(status) == 0
    assert (
        capsys.readouterr()
        .out.splitlines()[-1]
        .endswith(": https://github.com/Owner/Project/runs/1")
    )


def test_status_with_no_check_says_so(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with Ledger.open(tmp_path / "ledger.db"):
        pass
    assert main(["status", f"--ledger={tmp_path / 'ledger.db'}", "--checks"]) == 0
    assert capsys.readouterr().out == "no checks approved\n"
    assert main(["status", f"--ledger={tmp_path / 'ledger.db'}", "--checks", "--deliveries"]) == 2
