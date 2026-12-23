"""Approving and publishing a check: accepted, approved, posted once, a lost answer found.

A check is posted only while its commit is on a branch it was tested on (ADR 0043).
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness.bundle.manifest import Bundle
from orderwitness.bundle.review import Decision, append_review
from orderwitness.intake.github import GitHubApp, GitHubRefusedError, GitHubUnavailableError
from orderwitness.intake.github import HttpResponse as Answer
from orderwitness.intake.webhook import Allowlist
from orderwitness.ledger.records import Delivery, IntakeCode, PublicationState
from orderwitness.ledger.store import Ledger
from orderwitness.models import Verdict
from orderwitness.publish.publisher import Outcome, Published, PublishError, approve, publish
from tests.unit.ledger.helpers import FakeClock
from tests.unit.publish.helpers import SHA, github_bundle
from tests.unit.verdicts import Keys

HOUR = 3_600_000
ALLOWED = Allowlist.model_validate_json(
    json.dumps({"installations": [{"id": 7, "repository_id": 11, "repository": "Owner/Project"}]})
)


ON_BRANCH = {"status": "behind", "ahead_by": 0, "behind_by": 3}
DROPPED = {"status": "diverged", "ahead_by": 2, "behind_by": 1}


def ok(body: Any) -> Answer:
    return Answer(200, {}, json.dumps(body).encode())


@dataclass
class Checks:
    """GitHub for one repository: its check runs, workflow runs and branches, and what was asked.

    ``branches`` maps a branch to how the commit compares against it; a branch missing
    from it is gone.
    """

    runs: list[dict[str, Any]] = field(default_factory=list)
    workflow_runs: dict[int, dict[str, Any]] = field(default_factory=dict)
    branches: dict[str, dict[str, Any]] = field(default_factory=lambda: {"main": ON_BRANCH})
    default_branch: str = "main"
    lose_answer: bool = False
    refuse_post: int | None = None
    asked: list[tuple[str, str, Any]] = field(default_factory=list)

    def __call__(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
    ) -> Answer:
        sent = json.loads(body) if body else None
        path = url.split("?")[0]
        self.asked.append((method, path, sent))
        if url.endswith("/access_tokens"):
            return Answer(201, {}, b'{"token": "ghs_t"}')
        if "/actions/runs/" in path:
            return ok(self.workflow_runs[int(path.rsplit("/", 1)[1])])
        if "/compare/" in path:
            branch = path.split("/compare/", 1)[1].rsplit("...", 1)[0]
            compared = self.branches.get(branch)
            if compared is None:
                return Answer(404, {}, b'{"message": "Not Found"}')
            return ok(compared)
        if path.endswith("/repos/Owner/Project"):
            return ok({"id": 11, "default_branch": self.default_branch})
        if method == "GET":
            return ok({"total_count": len(self.runs), "check_runs": self.runs})
        if self.refuse_post is not None:
            return Answer(self.refuse_post, {}, b"{}")
        assert sent is not None
        number = len(self.runs) + 1
        run = sent | {"id": number, "html_url": f"https://github.com/Owner/Project/runs/{number}"}
        self.runs.append(run)
        if self.lose_answer:
            return Answer(502, {}, b"")
        return Answer(201, {}, json.dumps(run).encode())

    def posts(self) -> list[Any]:
        return [body for method, url, body in self.asked if url.endswith("/check-runs") and body]

    def permissions(self) -> list[Any]:
        """The permission each token was asked for, in order."""
        return [body["permissions"] for _, url, body in self.asked if url.endswith("_tokens")]

    def compared(self) -> list[str]:
        return [url.split("/compare/", 1)[1] for _, url, _ in self.asked if "/compare/" in url]


@pytest.fixture(scope="module")
def app_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def bundle(keys: Keys, tmp_path: Path) -> Bundle:
    made = github_bundle(keys, tmp_path / "finding")
    append_review(made, Decision.ACCEPTED, "reproduced locally")
    return made


@dataclass
class Publishing:
    ledger: Ledger
    bundle: Bundle
    keys: Keys
    github: Checks
    key: rsa.RSAPrivateKey

    def approve(self, **changes: Any) -> Any:
        fields: dict[str, Any] = {"approver": "maintainer", "lasts_ms": 24 * HOUR}
        return approve(self.ledger, self.bundle.directory, self.keys[1], **(fields | changes))

    def __call__(self, allowlist: Allowlist = ALLOWED, branch: str | None = "main") -> Published:
        app = GitHubApp("Iv23li", self.key, transport=self.github)
        return publish(
            self.ledger,
            self.bundle.directory,
            self.keys[1],
            app=app,
            allowlist=allowlist,
            branch=branch,
        )

    def tested(self, run_id: int, branch: str | None, *, sha: str = SHA) -> None:
        """Record a delivery of a failed run of ``sha`` on ``branch``."""
        number = len(self.ledger.deliveries()) + 1
        delivery = Delivery(
            installation=7,
            delivery_id=f"{number:08x}-0000-4000-8000-000000000000",
            received_ms=0,
            event="workflow_run",
            body_sha256=f"{number:064x}",
            code=IntakeCode.RECORDED,
            reason="a failed run",
            repository_id=11,
            sha=sha,
            workflow_run_id=run_id,
            run_attempt=1,
        )
        self.ledger.record_delivery(delivery)
        self.github.workflow_runs[run_id] = {
            "id": run_id,
            "head_sha": sha,
            "head_branch": branch,
            "repository": {"id": 11},
        }


@pytest.fixture
def publishing(
    ledger: Ledger, bundle: Bundle, keys: Keys, app_key: rsa.RSAPrivateKey
) -> Publishing:
    return Publishing(ledger, bundle, keys, Checks(), app_key)


def test_an_approved_check_is_posted_once_neutral_and_recorded(publishing: Publishing) -> None:
    approval, check = publishing.approve()
    assert (approval.check_digest, approval.sha) == (check.digest(), SHA)
    publication, posted, outcome, place = publishing()
    assert (outcome, posted, place) == (Outcome.POSTED, check, "on branch main")
    (body,) = publishing.github.posts()
    assert (body["conclusion"], body["status"], body["head_sha"]) == ("neutral", "completed", SHA)
    assert body["external_id"] == check.digest()
    assert body["output"] == {"title": check.title, "summary": check.summary}
    token_request = publishing.github.asked[0][2]
    assert token_request["repository_ids"] == [11]
    assert publishing.github.permissions() == [{"contents": "read"}, {"checks": "write"}]
    assert publishing.github.compared() == [f"main...{SHA}"]
    assert (publication.state, publication.check_run_id, publication.approval) == (
        PublicationState.PUBLISHED,
        1,
        1,
    )
    assert publication.html_url == "https://github.com/Owner/Project/runs/1"
    asked = len(publishing.github.asked)
    again, _, outcome, place = publishing()
    assert (again, outcome, place) == (publication, Outcome.ALREADY, None)
    assert len(publishing.github.asked) == asked


def test_a_lost_answer_is_found_on_github_and_never_posted_twice(publishing: Publishing) -> None:
    publishing.approve()
    publishing.github.lose_answer = True
    with pytest.raises(GitHubUnavailableError):
        publishing()
    (dispatched,) = publishing.ledger.publications()
    assert dispatched.state is PublicationState.DISPATCHED
    publishing.github.lose_answer = False
    publication, _, outcome, _ = publishing()
    assert (outcome, publication.check_run_id) == (Outcome.FOUND, 1)
    assert len(publishing.github.posts()) == 1
    assert len(publishing.github.runs) == 1


def test_a_refused_post_is_posted_again_once_github_has_no_such_run(
    publishing: Publishing,
) -> None:
    publishing.approve()
    publishing.github.refuse_post = 403
    with pytest.raises(GitHubRefusedError, match="403"):
        publishing()
    publishing.github.refuse_post = None
    publication, _, outcome, _ = publishing()
    assert (outcome, publication.check_run_id) == (Outcome.POSTED, 1)
    assert len(publishing.github.runs) == 1


def test_a_check_without_an_approval_in_force_is_not_sent(
    publishing: Publishing, clock: FakeClock
) -> None:
    with pytest.raises(PublishError, match=r"no approval of check \w+ is in force"):
        publishing()
    publishing.approve(lasts_ms=HOUR)
    clock.advance(HOUR)
    with pytest.raises(PublishError, match="is in force"):
        publishing()
    assert publishing.github.asked == []
    assert publishing.ledger.publications() == ()


def test_only_an_accepted_finding_is_approved_or_published(publishing: Publishing) -> None:
    publishing.approve()
    append_review(publishing.bundle, Decision.REJECTED, "the handle is wrong")
    with pytest.raises(PublishError, match="decision on bundle finding is rejected"):
        publishing()
    with pytest.raises(PublishError, match="is rejected"):
        publishing.approve()
    assert publishing.github.asked == []


def test_an_unreviewed_finding_cannot_be_approved(
    ledger: Ledger, keys: Keys, tmp_path: Path
) -> None:
    unreviewed = github_bundle(keys, tmp_path / "unreviewed")
    with pytest.raises(PublishError, match="is no decision"):
        approve(ledger, unreviewed.directory, keys[1], approver="maintainer", lasts_ms=HOUR)
    assert ledger.approvals() == ()


def test_approving_one_finding_does_not_approve_another(
    publishing: Publishing, keys: Keys, tmp_path: Path
) -> None:
    publishing.approve()
    other = github_bundle(keys, tmp_path / "other", Verdict.ORDER_WITNESS_ONLY)
    append_review(other, Decision.ACCEPTED, "the pair reproduces")
    publishing.bundle = other
    with pytest.raises(PublishError, match="no approval of check"):
        publishing()
    assert publishing.github.asked == []


def test_a_repository_not_on_the_allowlist_gets_no_check(publishing: Publishing) -> None:
    publishing.approve()
    elsewhere = Allowlist.model_validate_json(
        json.dumps({"installations": [{"id": 7, "repository_id": 12, "repository": "owner/x"}]})
    )
    with pytest.raises(PublishError, match="owner/project is not on the allowlist"):
        publishing(elsewhere)
    assert publishing.github.asked == []


def test_a_commit_a_force_push_dropped_is_not_posted_until_it_is_back(
    publishing: Publishing,
) -> None:
    publishing.approve()
    publishing.tested(51, "feature/x")
    publishing.github.branches = {"feature/x": DROPPED}
    with pytest.raises(PublishError) as stopped:
        publishing(branch=None)
    assert str(stopped.value) == (
        f"commit {SHA[:12]} is no longer on branch feature/x (GitHub compares it as diverged, "
        "2 ahead). A check is posted only while its commit is on a branch it was tested on "
        "(ADR 0043)"
    )
    assert publishing.github.posts() == []
    assert publishing.ledger.publications() == ()
    assert publishing.github.permissions() == [{"actions": "read"}, {"contents": "read"}]
    publishing.github.branches = {"feature/x": ON_BRANCH}
    publication, _, outcome, place = publishing(branch=None)
    assert (outcome, place, publication.state) == (
        Outcome.POSTED,
        "on branch feature/x",
        PublicationState.PUBLISHED,
    )


def test_the_recorded_runs_name_the_branch_not_the_owner(publishing: Publishing) -> None:
    publishing.approve()
    publishing.tested(51, "feature/x")
    with pytest.raises(PublishError, match="leave out --branch"):
        publishing(branch="main")
    assert publishing.github.asked == []


def test_a_finding_no_delivery_names_needs_its_branch_named(publishing: Publishing) -> None:
    publishing.approve()
    with pytest.raises(PublishError, match="name it with --branch"):
        publishing(branch=None)
    assert publishing.github.asked == []


def test_a_named_branch_that_could_change_a_url_is_never_asked_about(
    publishing: Publishing,
) -> None:
    publishing.approve()
    with pytest.raises(PublishError, match="not one this tool compares"):
        publishing(branch="../main")
    assert publishing.github.asked == []


@pytest.mark.parametrize(
    ("default", "posted"), [(ON_BRANCH, True), (DROPPED, False)], ids=["merged", "abandoned"]
)
def test_a_deleted_branch_counts_only_through_the_default_branch(
    publishing: Publishing, default: dict[str, Any], posted: bool
) -> None:
    publishing.approve()
    publishing.tested(51, "feature/x")
    publishing.github.branches = {"trunk": default}
    publishing.github.default_branch = "trunk"
    if posted:
        _, _, outcome, place = publishing(branch=None)
        assert (outcome, place) == (
            Outcome.POSTED,
            "on trunk, the default branch; branch feature/x is gone",
        )
    else:
        with pytest.raises(PublishError, match="not on trunk, the default branch, and branch"):
            publishing(branch=None)
        assert publishing.github.posts() == []
    assert publishing.github.compared() == [f"feature/x...{SHA}", f"trunk...{SHA}"]


def test_a_commit_still_on_any_branch_it_was_tested_on_is_posted(
    publishing: Publishing,
) -> None:
    publishing.approve()
    publishing.tested(51, "dropped")
    publishing.tested(52, "kept")
    publishing.tested(52, "kept")
    publishing.github.branches = {"dropped": DROPPED, "kept": ON_BRANCH}
    _, _, outcome, place = publishing(branch=None)
    assert (outcome, place) == (Outcome.POSTED, "on branch kept")
    asked_runs = [url for _, url, _ in publishing.github.asked if "/actions/runs/" in url]
    assert [url.rsplit("/", 1)[1] for url in asked_runs] == ["51", "52"]


def test_deliveries_for_other_commits_name_no_branch(publishing: Publishing) -> None:
    publishing.approve()
    publishing.tested(51, "feature/x", sha="b" * 40)
    with pytest.raises(PublishError, match="name it with --branch"):
        publishing(branch=None)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"head_sha": "b" * 40}, "no longer names commit"),
        ({"repository": {"id": 12}}, "no longer names commit"),
        ({"head_branch": None}, "names a branch"),
        ({"head_branch": "a..b"}, "not one this tool compares"),
    ],
)
def test_a_run_that_no_longer_names_the_commit_and_a_branch_stops_publication(
    publishing: Publishing, changes: dict[str, Any], message: str
) -> None:
    publishing.approve()
    publishing.tested(51, "feature/x")
    publishing.github.workflow_runs[51] |= changes
    with pytest.raises(PublishError, match=message):
        publishing(branch=None)
    assert publishing.github.compared() == []
    assert publishing.github.posts() == []


def test_a_lost_answer_is_found_whatever_the_branch_now_holds(publishing: Publishing) -> None:
    publishing.approve()
    publishing.tested(51, "feature/x")
    publishing.github.branches = {"feature/x": ON_BRANCH}
    publishing.github.lose_answer = True
    with pytest.raises(GitHubUnavailableError):
        publishing(branch=None)
    publishing.github.lose_answer = False
    publishing.github.branches = {"feature/x": DROPPED}
    publication, _, outcome, place = publishing(branch=None)
    assert (outcome, place, publication.check_run_id) == (Outcome.FOUND, None, 1)
    assert len(publishing.github.posts()) == 1


def test_a_post_lost_before_a_force_push_is_not_posted_after_it(
    publishing: Publishing,
) -> None:
    publishing.approve()
    publishing.tested(51, "feature/x")
    publishing.github.refuse_post = 502
    with pytest.raises(GitHubUnavailableError):
        publishing(branch=None)
    publishing.github.refuse_post = None
    publishing.github.branches = {"feature/x": DROPPED}
    with pytest.raises(PublishError, match="no longer on branch feature/x"):
        publishing(branch=None)
    (dispatched,) = publishing.ledger.publications()
    assert dispatched.state is PublicationState.DISPATCHED
    assert len(publishing.github.posts()) == 1  # the attempt GitHub refused, never repeated
    assert publishing.github.runs == []
