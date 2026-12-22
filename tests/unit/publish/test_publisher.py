"""Approving and publishing a check: accepted, approved, posted once, a lost answer found."""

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
from orderwitness.ledger.records import PublicationState
from orderwitness.ledger.store import Ledger
from orderwitness.models import Verdict
from orderwitness.publish.publisher import Outcome, PublishError, approve, publish
from tests.unit.ledger.helpers import FakeClock
from tests.unit.publish.helpers import SHA, github_bundle
from tests.unit.verdicts import Keys

HOUR = 3_600_000
ALLOWED = Allowlist.model_validate_json(
    json.dumps({"installations": [{"id": 7, "repository_id": 11, "repository": "Owner/Project"}]})
)


@dataclass
class Checks:
    """GitHub's check runs for one repository: what was created, and what was asked."""

    runs: list[dict[str, Any]] = field(default_factory=list)
    lose_answer: bool = False
    refuse_post: int | None = None
    asked: list[tuple[str, str, Any]] = field(default_factory=list)

    def __call__(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
    ) -> Answer:
        sent = json.loads(body) if body else None
        self.asked.append((method, url.split("?")[0], sent))
        if url.endswith("/access_tokens"):
            return Answer(201, {}, b'{"token": "ghs_t"}')
        if method == "GET":
            listed = {"total_count": len(self.runs), "check_runs": self.runs}
            return Answer(200, {}, json.dumps(listed).encode())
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

    def __call__(self, allowlist: Allowlist = ALLOWED) -> Any:
        app = GitHubApp("Iv23li", self.key, transport=self.github)
        return publish(
            self.ledger, self.bundle.directory, self.keys[1], app=app, allowlist=allowlist
        )


@pytest.fixture
def publishing(
    ledger: Ledger, bundle: Bundle, keys: Keys, app_key: rsa.RSAPrivateKey
) -> Publishing:
    return Publishing(ledger, bundle, keys, Checks(), app_key)


def test_an_approved_check_is_posted_once_neutral_and_recorded(publishing: Publishing) -> None:
    approval, check = publishing.approve()
    assert (approval.check_digest, approval.sha) == (check.digest(), SHA)
    publication, posted, outcome = publishing()
    assert (outcome, posted) == (Outcome.POSTED, check)
    (body,) = publishing.github.posts()
    assert (body["conclusion"], body["status"], body["head_sha"]) == ("neutral", "completed", SHA)
    assert body["external_id"] == check.digest()
    assert body["output"] == {"title": check.title, "summary": check.summary}
    token_request = publishing.github.asked[0][2]
    assert token_request == {"repository_ids": [11], "permissions": {"checks": "write"}}
    assert (publication.state, publication.check_run_id, publication.approval) == (
        PublicationState.PUBLISHED,
        1,
        1,
    )
    assert publication.html_url == "https://github.com/Owner/Project/runs/1"
    asked = len(publishing.github.asked)
    again, _, outcome = publishing()
    assert (again, outcome) == (publication, Outcome.ALREADY)
    assert len(publishing.github.asked) == asked


def test_a_lost_answer_is_found_on_github_and_never_posted_twice(publishing: Publishing) -> None:
    publishing.approve()
    publishing.github.lose_answer = True
    with pytest.raises(GitHubUnavailableError):
        publishing()
    (dispatched,) = publishing.ledger.publications()
    assert dispatched.state is PublicationState.DISPATCHED
    publishing.github.lose_answer = False
    publication, _, outcome = publishing()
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
    publication, _, outcome = publishing()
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
