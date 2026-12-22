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
    GitHubApp,
    GitHubRefusedError,
    GitHubUnavailableError,
    HttpResponse,
    Scope,
    app_jwt,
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
