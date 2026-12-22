"""The check a signed bundle would post: rendered from the verdict alone, with a stable digest."""

from pathlib import Path

import pytest

from orderwitness.bundle.manifest import BundleError
from orderwitness.intake.github import CHECK_NAME
from orderwitness.models import Verdict
from orderwitness.publish.check import CheckError, github_repository, load_check, render_check
from tests.unit.publish.helpers import SHA, github_bundle
from tests.unit.verdicts import Keys, make_keys


def test_a_supported_mechanism_s_check_carries_the_verdict_and_its_references(
    keys: Keys, tmp_path: Path
) -> None:
    bundle = github_bundle(keys, tmp_path / "parse-it")
    check = render_check(bundle)
    assert (check.repository, check.sha, check.name) == ("owner/project", SHA, CHECK_NAME)
    assert check.title == "Mechanism supported: env:FEATURE_FLAG"
    summary = check.summary
    assert summary.startswith("**Advisory.** This check never passes or fails a commit")
    assert "| Polluter | `t.py::test_polluter` |" in summary
    assert "| Victim | `t.py::test_victim` |" in summary
    assert "| alone | `pass` | 3/3 |" in summary
    assert "| transfer | `target_fail` | 3/3 |" in summary
    assert f"manifest SHA-256 `{bundle.manifest_sha256}`" in summary
    assert f"verifier key `{bundle.signed.statement.verifier.key_id}`" in summary
    assert "ow replay parse-it/manifest.json" in summary
    assert "uid" not in summary
    assert render_check(bundle) == check
    assert render_check(bundle).digest() == check.digest()


@pytest.mark.parametrize(
    ("verdict", "title", "arm"),
    [
        (
            Verdict.ORDER_WITNESS_ONLY,
            "Order witness only: env:FEATURE_FLAG does not explain the failure",
            "| transfer | `target_fail` | 0/3 (other: pass) |",
        ),
        (
            Verdict.INCONCLUSIVE,
            "Inconclusive: no order witness was established",
            "| pair | `target_fail` | 0/3 (other: pass) |",
        ),
    ],
)
def test_other_findings_say_what_they_are_and_where_the_arms_disagreed(
    keys: Keys, tmp_path: Path, verdict: Verdict, title: str, arm: str
) -> None:
    check = render_check(github_bundle(keys, tmp_path / "b", verdict))
    assert check.title == title
    assert arm in check.summary


def test_a_stale_verdict_is_not_published(keys: Keys, tmp_path: Path) -> None:
    with pytest.raises(CheckError, match="a stale verdict reports on no trial"):
        render_check(github_bundle(keys, tmp_path / "b", Verdict.STALE))


@pytest.mark.parametrize(
    ("url", "full_name"),
    [
        ("https://github.com/owner/project", "owner/project"),
        ("https://github.com/Owner-1/my.project_2.git", "Owner-1/my.project_2"),
        ("https://github.com/owner/project/", "owner/project"),
    ],
)
def test_a_github_url_gives_the_repository_s_full_name(url: str, full_name: str) -> None:
    assert github_repository(url) == full_name


@pytest.mark.parametrize(
    "url",
    [
        "https://example.invalid/owner/project",
        "https://gitlab.com/owner/project",
        "https://github.com/owner",
        "https://github.com/owner/project/tree/main",
        "http://github.com/owner/project",
    ],
)
def test_a_repository_not_on_github_cannot_carry_a_check(url: str) -> None:
    with pytest.raises(CheckError, match=r"is not a repository on github\.com"):
        github_repository(url)


def test_the_digest_binds_every_field_that_is_posted(keys: Keys, tmp_path: Path) -> None:
    check = render_check(github_bundle(keys, tmp_path / "b"))
    changed = [
        check.model_copy(update={"repository": "owner/other"}),
        check.model_copy(update={"sha": "b" * 40}),
        check.model_copy(update={"title": check.title + "."}),
        check.model_copy(update={"summary": check.summary + "."}),
    ]
    assert len({check.digest(), *(c.digest() for c in changed)}) == 5


def test_a_bundle_signed_by_another_key_is_refused(keys: Keys, tmp_path: Path) -> None:
    github_bundle(keys, tmp_path / "b")
    _, stranger = make_keys(tmp_path / "stranger")
    with pytest.raises(BundleError):
        load_check(tmp_path / "b", stranger)
    _, check = load_check(tmp_path / "b", keys[1])
    assert check.repository == "owner/project"
