"""The App's GitHub calls against a stand-in transport: what is sent, and what is refused."""

import base64
import http.server
import json
import threading
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from orderwitness.intake.github import (
    API,
    API_VERSION,
    ARTIFACT_NAME,
    CHECK_NAME,
    MAX_DELIVERY_PAGES,
    MAX_LOGGED_BYTES,
    GitHubApp,
    GitHubRefusedError,
    GitHubUnavailableError,
    HttpResponse,
    Scope,
    app_jwt,
    check_branch_name,
    http_transport,
    load_app_key,
)
from orderwitness.intake.webhook import IntakeConfigError

CLIENT_ID = "Iv23liOrderWitness"
NOW = 1_800_000_000
TOKEN = "ghs_" + "x" * 90
SHA = "c" * 40


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@dataclass
class Request:
    method: str
    url: str
    headers: Mapping[str, str]
    body: bytes | None
    limit: int


@dataclass
class StandIn:
    """Answers each request with the next queued response and keeps what was asked."""

    responses: list[HttpResponse]
    requests: list[Request] = field(default_factory=list)

    def __call__(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
    ) -> HttpResponse:
        self.requests.append(Request(method, url, headers, body, limit))
        return self.responses.pop(0)


def answer(status: int, body: Any = b"", **headers: str) -> HttpResponse:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return HttpResponse(status, headers, raw)


def app(key: rsa.RSAPrivateKey, *responses: HttpResponse) -> tuple[GitHubApp, StandIn]:
    stand_in = StandIn(list(responses))
    return GitHubApp(CLIENT_ID, key, transport=stand_in, clock=lambda: NOW + 0.7), stand_in


def decode(part: str) -> Any:
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def test_the_jwt_is_rs256_from_the_client_id_and_short_lived(key: rsa.RSAPrivateKey) -> None:
    jwt = app_jwt(CLIENT_ID, key, NOW)
    header, claims, signature = jwt.split(".")
    assert decode(header) == {"alg": "RS256", "typ": "JWT"}
    assert decode(claims) == {"iat": NOW - 60, "exp": NOW + 540, "iss": CLIENT_ID}
    key.public_key().verify(
        base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)),
        f"{header}.{claims}".encode(),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )


def test_the_token_is_asked_for_one_repository_and_actions_read(key: rsa.RSAPrivateKey) -> None:
    github, stand_in = app(key, answer(201, {"token": TOKEN, "expires_at": "x", "extra": 1}))
    assert github.installation_token(41, 9001) == TOKEN
    (sent,) = stand_in.requests
    assert (sent.method, sent.url) == ("POST", f"{API}/app/installations/41/access_tokens")
    assert json.loads(sent.body or b"") == {
        "permissions": {"actions": "read"},
        "repository_ids": [9001],
    }
    assert sent.headers["Authorization"].removeprefix("Bearer ") == app_jwt(CLIENT_ID, key, NOW)
    assert sent.headers["X-GitHub-Api-Version"] == API_VERSION
    assert sent.headers["Accept"] == "application/vnd.github+json"
    assert sent.headers["User-Agent"] == "orderwitness"


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, GitHubRefusedError),
        (404, GitHubRefusedError),
        (422, GitHubRefusedError),
        (429, GitHubUnavailableError),
        (502, GitHubUnavailableError),
    ],
)
def test_refusals_and_outages_are_told_apart(
    key: rsa.RSAPrivateKey, status: int, error: type[Exception]
) -> None:
    github, _ = app(key, answer(status, {"message": "no"}))
    with pytest.raises(error):
        github.installation_token(41, 9001)


@pytest.mark.parametrize(
    "body",
    [b"not json", {"token": ""}, {"token": "has space"}, {"nothing": 1}, b"x" * (1024 * 1024 + 1)],
)
def test_a_token_answer_that_is_not_a_token_is_refused(key: rsa.RSAPrivateKey, body: Any) -> None:
    github, _ = app(key, answer(201, body))
    with pytest.raises(GitHubRefusedError, match="installation token"):
        github.installation_token(41, 9001)


def artifact(number: int, name: str = ARTIFACT_NAME, **run: Any) -> dict[str, Any]:
    return {
        "id": number,
        "name": name,
        "size_in_bytes": 2048,
        "expired": False,
        "archive_download_url": "https://ignored",
        "workflow_run": {"id": 77, "repository_id": 9001, "head_sha": SHA} | run,
    }


def test_artifacts_are_listed_by_name_with_the_token(key: rsa.RSAPrivateKey) -> None:
    listed = {"total_count": 2, "artifacts": [artifact(5), artifact(6, "other")]}
    github, stand_in = app(key, answer(200, listed))
    (found,) = github.run_artifacts(TOKEN, "owner/project", 77)
    assert (found.id, found.size_in_bytes, found.expired) == (5, 2048, False)
    assert found.workflow_run is not None
    assert (found.workflow_run.id, found.workflow_run.head_sha) == (77, SHA)
    (sent,) = stand_in.requests
    assert sent.url == (
        f"{API}/repos/owner/project/actions/runs/77/artifacts?name={ARTIFACT_NAME}&per_page=100"
    )
    assert sent.headers["Authorization"] == f"Bearer {TOKEN}"


def test_the_archive_is_fetched_from_the_redirect_without_the_token(
    key: rsa.RSAPrivateKey,
) -> None:
    where = "https://storage.example/blob?sig=abc"
    github, stand_in = app(key, answer(302, location=where), answer(200, b"PK archive"))
    assert github.download(TOKEN, "owner/project", 5, 4096) == b"PK archive"
    to_github, to_storage = stand_in.requests
    assert to_github.url == f"{API}/repos/owner/project/actions/artifacts/5/zip"
    assert to_github.headers["Authorization"] == f"Bearer {TOKEN}"
    assert to_storage.url == where
    assert to_storage.headers == {"User-Agent": "orderwitness"}
    assert to_storage.limit == 4096


@pytest.mark.parametrize(
    ("responses", "error"),
    [
        ([answer(302, location="http://storage.example/blob")], GitHubRefusedError),
        ([answer(302)], GitHubRefusedError),
        ([answer(410)], GitHubRefusedError),
        ([answer(302, location="https://s.example/b"), answer(403)], GitHubRefusedError),
        ([answer(302, location="https://s.example/b"), answer(503)], GitHubUnavailableError),
    ],
)
def test_a_download_that_is_not_a_clean_redirect_is_refused(
    key: rsa.RSAPrivateKey, responses: list[HttpResponse], error: type[Exception]
) -> None:
    github, _ = app(key, *responses)
    with pytest.raises(error):
        github.download(TOKEN, "owner/project", 5, 4096)


def test_a_commit_archive_is_fetched_from_the_redirect_without_the_token(
    key: rsa.RSAPrivateKey,
) -> None:
    where = "https://codeload.example/owner/project/legacy.tar.gz/" + SHA + "?token=abc"
    github, stand_in = app(key, answer(302, location=where), answer(200, b"\x1f\x8b archive"))
    assert github.tarball(TOKEN, "owner/project", SHA, 4096) == b"\x1f\x8b archive"
    to_github, to_storage = stand_in.requests
    assert to_github.url == f"{API}/repos/owner/project/tarball/{SHA}"
    assert to_github.headers["Authorization"] == f"Bearer {TOKEN}"
    assert to_storage.url == where
    assert to_storage.headers == {"User-Agent": "orderwitness"}
    assert to_storage.limit == 4096


def test_a_commit_archive_needs_a_full_sha_and_a_clean_redirect(key: rsa.RSAPrivateKey) -> None:
    github, stand_in = app(key)
    for ref in ("main", SHA[:12], "../" + SHA[3:]):
        with pytest.raises(ValueError, match="not a full commit SHA"):
            github.tarball(TOKEN, "owner/project", ref, 4096)
    assert stand_in.requests == []
    github, _ = app(key, answer(302, location="http://codeload.example/x"))
    with pytest.raises(GitHubRefusedError, match="the source archive"):
        github.tarball(TOKEN, "owner/project", SHA, 4096)


def test_a_client_id_must_look_like_one(key: rsa.RSAPrivateKey) -> None:
    with pytest.raises(IntakeConfigError, match="not an App client ID"):
        GitHubApp("has space", key)


def write_key(path: Path, key: Any, mode: int = 0o600) -> Path:
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    path.chmod(mode)
    return path


def test_the_app_key_is_an_rsa_pem_only_its_owner_may_read(
    tmp_path: Path, key: rsa.RSAPrivateKey
) -> None:
    good = write_key(tmp_path / "app.pem", key)
    assert load_app_key(good).public_key().public_numbers() == key.public_key().public_numbers()
    with pytest.raises(IntakeConfigError, match="only its owner may read"):
        load_app_key(write_key(tmp_path / "shared.pem", key, 0o640))
    with pytest.raises(IntakeConfigError, match="does not hold an RSA key"):
        load_app_key(write_key(tmp_path / "ec.pem", ec.generate_private_key(ec.SECP256R1())))
    (tmp_path / "junk.pem").write_text("not a key")
    (tmp_path / "junk.pem").chmod(0o600)
    with pytest.raises(IntakeConfigError, match="not an unencrypted PEM key"):
        load_app_key(tmp_path / "junk.pem")


class _Redirecting(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(302)
        self.send_header("Location", "http://127.0.0.1:9/elsewhere")
        self.send_header("Content-Length", "64")
        self.end_headers()
        self.wfile.write(b"z" * 64)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def loopback() -> Iterator[str]:
    server = http.server.HTTPServer(("127.0.0.1", 0), _Redirecting)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_the_transport_follows_nothing_and_reads_only_what_it_may(loopback: str) -> None:
    got = http_transport("GET", f"{loopback}/x", {"User-Agent": "t"}, None, 9)
    assert got.status == 302
    assert got.headers["location"] == "http://127.0.0.1:9/elsewhere"
    assert got.body == b"z" * 10


def test_the_transport_fetches_only_https_beyond_loopback() -> None:
    with pytest.raises(ValueError, match="only https URLs"):
        http_transport("GET", "http://example.org/x", {}, None, 9)


def check_run(number: int = 8, **changes: Any) -> dict[str, Any]:
    return {
        "id": number,
        "name": CHECK_NAME,
        "head_sha": SHA,
        "external_id": "d" * 64,
        "html_url": f"https://github.com/owner/project/runs/{number}",
        "conclusion": "neutral",
    } | changes


@pytest.mark.parametrize(
    ("scope", "permissions"),
    [
        (Scope.ACTIONS_READ, {"actions": "read"}),
        (Scope.CHECKS_WRITE, {"checks": "write"}),
        (Scope.CONTENTS_READ, {"contents": "read"}),
    ],
)
def test_each_token_is_asked_for_one_repository_and_one_permission(
    key: rsa.RSAPrivateKey, scope: Scope, permissions: dict[str, str]
) -> None:
    github, stand_in = app(key, answer(201, {"token": TOKEN}))
    assert github.installation_token(41, 9001, scope) == TOKEN
    (sent,) = stand_in.requests
    assert json.loads(sent.body or b"") == {"permissions": permissions, "repository_ids": [9001]}


def test_a_check_run_is_always_completed_and_neutral(key: rsa.RSAPrivateKey) -> None:
    github, stand_in = app(key, answer(201, check_run()))
    made = github.create_check_run(
        TOKEN, "owner/project", sha=SHA, external_id="d" * 64, title="t", summary="s"
    )
    assert (made.id, made.html_url) == (8, "https://github.com/owner/project/runs/8")
    (sent,) = stand_in.requests
    assert (sent.method, sent.url) == ("POST", f"{API}/repos/owner/project/check-runs")
    assert sent.headers["Authorization"] == f"Bearer {TOKEN}"
    assert json.loads(sent.body or b"") == {
        "name": "OrderWitness",
        "head_sha": SHA,
        "external_id": "d" * 64,
        "status": "completed",
        "conclusion": "neutral",
        "output": {"title": "t", "summary": "s"},
    }


@pytest.mark.parametrize(
    "changes", [{"head_sha": "e" * 40}, {"external_id": "other"}, {"name": "Other"}]
)
def test_a_created_check_run_that_is_not_the_one_posted_is_refused(
    key: rsa.RSAPrivateKey, changes: dict[str, Any]
) -> None:
    github, _ = app(key, answer(201, check_run(**changes)))
    with pytest.raises(GitHubRefusedError, match="not the one that was posted"):
        github.create_check_run(
            TOKEN, "owner/project", sha=SHA, external_id="d" * 64, title="t", summary="s"
        )


def test_a_summary_over_github_s_limit_is_never_sent(key: rsa.RSAPrivateKey) -> None:
    github, stand_in = app(key)
    with pytest.raises(ValueError, match="at most 65535 characters"):
        github.create_check_run(
            TOKEN, "owner/project", sha=SHA, external_id="x", title="t", summary="s" * 65_536
        )
    assert stand_in.requests == []


def test_check_runs_are_listed_by_name_on_the_commit_page_by_page(key: rsa.RSAPrivateKey) -> None:
    first = {"total_count": 3, "check_runs": [check_run(1), check_run(2, name="Other")]}
    second = {"total_count": 3, "check_runs": [check_run(3, head_sha="e" * 40)]}
    github, stand_in = app(key, answer(200, first), answer(200, second))
    assert [run.id for run in github.check_runs(TOKEN, "owner/project", SHA)] == [1]
    assert [r.url for r in stand_in.requests] == [
        f"{API}/repos/owner/project/commits/{SHA}/check-runs"
        f"?check_name=OrderWitness&filter=all&per_page=100&page={page}"
        for page in (1, 2)
    ]


def test_check_runs_stop_at_an_empty_page(key: rsa.RSAPrivateKey) -> None:
    github, stand_in = app(key, answer(200, {"total_count": 5, "check_runs": []}))
    assert github.check_runs(TOKEN, "owner/project", SHA) == ()
    assert len(stand_in.requests) == 1


def test_a_workflow_run_gives_the_branch_and_commit_it_ran_on(key: rsa.RSAPrivateKey) -> None:
    run = {"id": 51, "head_sha": SHA, "head_branch": "feature/x", "repository": {"id": 9001}}
    github, stand_in = app(key, answer(200, run | {"event": "push", "status": "completed"}))
    found = github.workflow_run(TOKEN, "owner/project", 51)
    assert (found.head_branch, found.head_sha, found.repository.id) == ("feature/x", SHA, 9001)
    (sent,) = stand_in.requests
    assert (sent.method, sent.url) == ("GET", f"{API}/repos/owner/project/actions/runs/51")
    assert sent.headers["Authorization"] == f"Bearer {TOKEN}"


@pytest.mark.parametrize(
    ("status", "ahead", "on_branch"),
    [
        ("identical", 0, True),
        ("behind", 0, True),
        ("ahead", 2, False),
        ("diverged", 8, False),
    ],
)
def test_a_commit_is_on_a_branch_only_if_the_branch_holds_all_of_it(
    key: rsa.RSAPrivateKey, status: str, ahead: int, on_branch: bool
) -> None:
    compared = {"status": status, "ahead_by": ahead, "behind_by": 74, "files": []}
    github, stand_in = app(key, answer(200, compared))
    comparison = github.compare(TOKEN, "owner/project", "feature/x", SHA)
    assert comparison is not None
    assert comparison.on_branch is on_branch
    (sent,) = stand_in.requests
    assert sent.url == f"{API}/repos/owner/project/compare/feature/x...{SHA}?per_page=1"


def test_a_branch_that_does_not_exist_compares_as_none(key: rsa.RSAPrivateKey) -> None:
    github, _ = app(key, answer(404, {"message": "Not Found"}))
    assert github.compare(TOKEN, "owner/project", "gone", SHA) is None


@pytest.mark.parametrize("status", [403, 422])
def test_another_refusal_to_compare_is_not_taken_for_a_missing_branch(
    key: rsa.RSAPrivateKey, status: int
) -> None:
    github, _ = app(key, answer(status, {"message": "no"}))
    with pytest.raises(GitHubRefusedError) as refused:
        github.compare(TOKEN, "owner/project", "main", SHA)
    assert refused.value.status == status


@pytest.mark.parametrize(
    "branch",
    ["", "a..b", "-x", ".x", "/x", "x/", "x//y", "x.", "a b", "x?y", "x#y", "x%2e", "é", "x" * 256],
)
def test_a_branch_name_that_could_change_the_url_is_never_sent(
    key: rsa.RSAPrivateKey, branch: str
) -> None:
    github, stand_in = app(key)
    with pytest.raises(ValueError, match="not one this tool compares"):
        github.compare(TOKEN, "owner/project", branch, SHA)
    assert stand_in.requests == []


@pytest.mark.parametrize("branch", ["main", "feature/policy-7", "release_1.2", "a+b", "x" * 255])
def test_ordinary_branch_names_are_compared(branch: str) -> None:
    assert check_branch_name(branch) == branch


def test_a_comparison_needs_a_full_sha(key: rsa.RSAPrivateKey) -> None:
    github, stand_in = app(key)
    with pytest.raises(ValueError, match="not a full commit SHA"):
        github.compare(TOKEN, "owner/project", "main", "abc123")
    assert stand_in.requests == []


def test_the_default_branch_is_read_from_the_repository(key: rsa.RSAPrivateKey) -> None:
    github, stand_in = app(key, answer(200, {"id": 9001, "default_branch": "trunk"}))
    assert github.default_branch(TOKEN, "owner/project") == "trunk"
    (sent,) = stand_in.requests
    assert sent.url == f"{API}/repos/owner/project"


def test_a_default_branch_name_that_could_change_a_url_is_refused(
    key: rsa.RSAPrivateKey,
) -> None:
    github, _ = app(key, answer(200, {"default_branch": "../main"}))
    with pytest.raises(ValueError, match="not one this tool compares"):
        github.default_branch(TOKEN, "owner/project")


def logged(attempt: int, guid: str, event: str = "workflow_run", **fields: Any) -> dict[str, Any]:
    item = {
        "id": attempt,
        "guid": guid,
        "event": event,
        "delivered_at": "2026-12-23T04:00:00Z",
        "redelivery": False,
        "installation_id": 7,
        "status_code": 502,
        "action": "completed",
        "repository_id": 70,
    }
    return {**item, **fields}


def next_page(cursor: str, host: str = "api.github.com") -> str:
    return f'<https://{host}/app/hook/deliveries?per_page=100&cursor={cursor}>; rel="next"'


def test_the_delivery_log_is_read_page_by_page_with_the_app_s_own_jwt(
    key: rsa.RSAPrivateKey,
) -> None:
    github, stand_in = app(
        key,
        answer(200, [logged(12, "g-2"), logged(11, "g-1")], link=next_page("v1_11")),
        answer(200, [logged(10, "g-1", redelivery=True)]),
    )
    log = github.hook_deliveries()
    assert log.complete
    assert [(d.id, d.guid, d.redelivery) for d in log.deliveries] == [
        (12, "g-2", False),
        (11, "g-1", False),
        (10, "g-1", True),
    ]
    first, second = stand_in.requests
    assert first.url == f"{API}/app/hook/deliveries?per_page=100"
    assert second.url == f"{API}/app/hook/deliveries?per_page=100&cursor=v1_11"
    for sent in stand_in.requests:
        assert sent.method == "GET"
        assert sent.headers["Authorization"].removeprefix("Bearer ") == app_jwt(CLIENT_ID, key, NOW)


def test_only_the_next_link_s_cursor_is_used_never_its_url(key: rsa.RSAPrivateKey) -> None:
    github, stand_in = app(
        key,
        answer(200, [logged(2, "g-2")], link=next_page("v1_2", host="elsewhere.invalid")),
        answer(200, []),
    )
    github.hook_deliveries()
    assert stand_in.requests[1].url == f"{API}/app/hook/deliveries?per_page=100&cursor=v1_2"


@pytest.mark.parametrize(
    "link",
    [
        '<https://api.github.com/app/hook/deliveries?per_page=100>; rel="next"',
        next_page("v1 2"),
        next_page("v1_2&cursor=v1_3"),
    ],
)
def test_a_next_link_without_one_plain_cursor_is_refused(key: rsa.RSAPrivateKey, link: str) -> None:
    github, _ = app(key, answer(200, [logged(2, "g-2")], link=link))
    with pytest.raises(GitHubRefusedError, match="no usable cursor"):
        github.hook_deliveries()


def test_a_log_longer_than_the_bound_is_read_up_to_it_and_said_to_be_incomplete(
    key: rsa.RSAPrivateKey,
) -> None:
    pages = [
        answer(200, [logged(100 - page, f"g-{page}")], link=next_page(f"v1_{page}"))
        for page in range(MAX_DELIVERY_PAGES)
    ]
    github, stand_in = app(key, *pages)
    log = github.hook_deliveries()
    assert (log.complete, len(log.deliveries)) == (False, MAX_DELIVERY_PAGES)
    assert len(stand_in.requests) == MAX_DELIVERY_PAGES


@pytest.mark.parametrize("body", [{"items": []}, [{"id": 0, "guid": "g"}], b"not json"])
def test_a_delivery_log_that_is_not_a_list_of_deliveries_is_refused(
    key: rsa.RSAPrivateKey, body: Any
) -> None:
    github, _ = app(key, answer(200, body))
    with pytest.raises(GitHubRefusedError, match="the delivery log"):
        github.hook_deliveries()


def test_a_logged_delivery_gives_its_headers_and_parsed_payload(key: rsa.RSAPrivateKey) -> None:
    payload = {"action": "completed", "installation": {"id": 7}, "number": 1.5}
    detail = {
        "id": 12,
        "guid": "g-2",
        "request": {"headers": {"X-GitHub-Event": "workflow_run"}, "payload": payload},
        "response": {"headers": {}, "payload": None},
    }
    github, stand_in = app(key, answer(200, detail))
    request = github.hook_delivery(12)
    assert (dict(request.headers), request.payload) == ({"X-GitHub-Event": "workflow_run"}, payload)
    sent = stand_in.requests[0]
    assert (sent.url, sent.limit) == (f"{API}/app/hook/deliveries/12", MAX_LOGGED_BYTES)
    assert sent.headers["Authorization"].removeprefix("Bearer ") == app_jwt(CLIENT_ID, key, NOW)


@pytest.mark.parametrize(
    "body",
    [
        b"x" * (MAX_LOGGED_BYTES + 1),
        b"[]",
        {"request": {"payload": {}}},
        {"request": {"headers": {"X-GitHub-Event": 1}, "payload": {}}},
        {"request": {"headers": ["X-GitHub-Event"], "payload": {}}},
    ],
)
def test_a_logged_delivery_that_is_too_large_or_not_a_request_is_refused(
    key: rsa.RSAPrivateKey, body: Any
) -> None:
    github, _ = app(key, answer(200, body))
    with pytest.raises(GitHubRefusedError, match="logged delivery 12"):
        github.hook_delivery(12)


def test_an_outage_while_reading_the_log_is_unavailable_not_refused(key: rsa.RSAPrivateKey) -> None:
    github, _ = app(key, answer(503), answer(200, logged(1, "g")))
    with pytest.raises(GitHubUnavailableError):
        github.hook_deliveries()
