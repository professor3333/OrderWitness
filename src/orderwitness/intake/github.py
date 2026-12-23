"""The GitHub App calls a pull, a fetch and a check need, and nothing else (ADRs 0034, 0035, 0042).

An App JWT is signed for each fetch or publication and exchanged for an
installation token limited to one repository and the one permission the call
needs. The token lives only in memory. Responses are bounded before they are
read, redirects are never followed with credentials, and every response that
names a run is checked by the caller against what it asked for. A check run is
always posted completed and ``neutral``: no caller can choose otherwise.
"""

from __future__ import annotations

import base64
import http.client
import json
import re
import ssl
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from orderwitness.intake.listener import is_loopback
from orderwitness.intake.webhook import IntakeConfigError, read_private

API = "https://api.github.com"
API_VERSION = "2026-03-10"
"""The REST API version GitHub's documentation gave on 2026-12-22."""
ARTIFACT_NAME = "orderwitness-events"
CHECK_NAME = "OrderWitness"
CHECK_CONCLUSION = "neutral"
"""Every check this App posts is advisory: it never passes or fails a commit (ADR 0035)."""
MAX_SUMMARY_CHARS = 65_535
"""GitHub's documented maximum for a check run's output summary."""
MAX_CHECK_PAGES = 10
TIMEOUT_S = 30
MAX_JSON_BYTES = 1024 * 1024
MAX_DELIVERY_PAGES = 20
"""Pages of 100 read from the App's delivery log, which GitHub keeps for three days."""
MAX_LOGGED_BYTES = 2 * 1024 * 1024
"""A logged delivery holds its payload, which intake allows up to 1 MiB, with its headers."""
JWT_BACKDATE_S = 60
"""GitHub recommends ``iat`` 60 seconds in the past, for clock drift."""
JWT_LIFETIME_S = 9 * 60
"""Under GitHub's 10-minute maximum, counted from now."""
_CLIENT_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


class Scope(StrEnum):
    """The one permission an installation token is asked for."""

    ACTIONS_READ = "actions:read"
    CHECKS_WRITE = "checks:write"
    CONTENTS_READ = "contents:read"

    @property
    def permissions(self) -> dict[str, str]:
        name, level = self.value.split(":")
        return {name: level}


class GitHubUnavailableError(Exception):
    """GitHub could not be reached or answered with a server error: nothing is recorded."""


class GitHubRefusedError(Exception):
    """GitHub answered a request with a refusal, such as 401, 403, 404 or 410."""

    def __init__(self, status: int, what: str) -> None:
        super().__init__(f"GitHub answered {status} to {what}")
        self.status = status


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: Mapping[str, str]
    """Header names in lowercase."""
    body: bytes


Transport = Callable[[str, str, Mapping[str, str], bytes | None, int], HttpResponse]
"""``(method, url, headers, body, limit)``: read at most ``limit + 1`` bytes; follow nothing."""


def http_transport(
    method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
) -> HttpResponse:
    """One request over HTTPS (plain HTTP only to a loopback address, for tests)."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    connection: http.client.HTTPConnection
    if parts.scheme == "https":
        connection = http.client.HTTPSConnection(
            host, parts.port, timeout=TIMEOUT_S, context=ssl.create_default_context()
        )
    elif parts.scheme == "http" and is_loopback(host):
        connection = http.client.HTTPConnection(host, parts.port, timeout=TIMEOUT_S)
    else:
        raise ValueError(f"only https URLs are fetched, not {parts.scheme}://{host}")
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    try:
        connection.request(method, target, body=body, headers=dict(headers))
        response = connection.getresponse()
        data = response.read(limit + 1)
        named = {name.lower(): value for name, value in response.getheaders()}
        return HttpResponse(response.status, named, data)
    except (OSError, http.client.HTTPException) as error:
        raise GitHubUnavailableError(f"{method} {host}: {error}") from error
    finally:
        connection.close()


def load_app_key(path: Path) -> rsa.RSAPrivateKey:
    """The App's private key, from a PEM file only its owner may read."""
    pem = read_private(path, "App key")
    try:
        key = serialization.load_pem_private_key(pem, password=None)
    except (ValueError, TypeError) as error:
        raise IntakeConfigError(f"the App key file {path} is not an unencrypted PEM key") from error
    if not isinstance(key, rsa.RSAPrivateKey):
        raise IntakeConfigError(f"the App key file {path} does not hold an RSA key")
    return key


def app_jwt(client_id: str, key: rsa.RSAPrivateKey, now_s: int) -> str:
    """A JWT that identifies the App to GitHub for at most ``JWT_LIFETIME_S`` seconds."""
    header = {"alg": "RS256", "typ": "JWT"}
    claims = {"iat": now_s - JWT_BACKDATE_S, "exp": now_s + JWT_LIFETIME_S, "iss": client_id}
    signing_input = f"{_b64(_json(header))}.{_b64(_json(claims))}"
    signature = key.sign(signing_input.encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return f"{signing_input}.{_b64(signature)}"


class _Lenient(BaseModel):
    """A GitHub response: the fields used are checked, any others ignored."""

    model_config = ConfigDict(extra="ignore", frozen=True)


class ArtifactRun(_Lenient):
    id: int = Field(ge=1)
    repository_id: int = Field(ge=1)
    head_sha: str = Field(pattern=r"^[0-9a-f]{40}$")


class Artifact(_Lenient):
    id: int = Field(ge=1)
    name: str
    size_in_bytes: int = Field(ge=0)
    expired: bool
    workflow_run: ArtifactRun | None = None


class _Artifacts(_Lenient):
    total_count: int = Field(ge=0)
    artifacts: tuple[Artifact, ...]


class CheckRun(_Lenient):
    id: int = Field(ge=1)
    name: str
    head_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    external_id: str | None = None
    html_url: str | None = None


class _CheckRuns(_Lenient):
    total_count: int = Field(ge=0)
    check_runs: tuple[CheckRun, ...]


class _Repository(_Lenient):
    id: int = Field(ge=1)


class WorkflowRun(_Lenient):
    """A workflow run as GitHub reports it now: the commit and branch it ran on."""

    id: int = Field(ge=1)
    head_sha: str = Field(pattern=r"^[0-9a-f]{40}$")
    head_branch: str | None = None
    repository: _Repository


class Comparison(_Lenient):
    """How a commit stands against a branch: GitHub's compare of ``BRANCH...SHA``."""

    status: Literal["ahead", "behind", "identical", "diverged"]
    ahead_by: int = Field(ge=0)
    behind_by: int = Field(ge=0)

    @property
    def on_branch(self) -> bool:
        """Whether the commit is the branch's head or one of its ancestors (ADR 0043)."""
        return self.status in ("identical", "behind") and self.ahead_by == 0


class _RepositoryInfo(_Lenient):
    default_branch: str = Field(min_length=1, max_length=255)


class _Token(_Lenient):
    token: str = Field(min_length=1, max_length=4096, pattern=r"^[\x21-\x7e]+$")


class HookDelivery(_Lenient):
    """One attempt in the App's delivery log; a redelivery is another attempt, same ``guid``."""

    id: int = Field(ge=1)
    """Rises with the time of delivery."""
    guid: str = Field(min_length=1, max_length=64)
    event: str = Field(min_length=1, max_length=64)
    redelivery: bool = False
    installation_id: int | None = Field(default=None, ge=1)
    status_code: int | None = None


_HOOK_DELIVERIES = TypeAdapter(tuple[HookDelivery, ...])
_CURSOR = re.compile(r"[A-Za-z0-9_=-]{1,256}")


@dataclass(frozen=True)
class DeliveryLog:
    """The attempts read from the App's delivery log, newest first."""

    deliveries: tuple[HookDelivery, ...]
    complete: bool
    """False if the log had more than ``MAX_DELIVERY_PAGES`` pages, so the oldest were not read."""


@dataclass(frozen=True)
class LoggedRequest:
    """A delivery as GitHub logged sending it: its headers, and its payload as parsed JSON."""

    headers: Mapping[str, str]
    payload: Any


class GitHubApp:
    """Requests made as one App. Construct it once per fetch; it holds no token."""

    def __init__(
        self,
        client_id: str,
        key: rsa.RSAPrivateKey,
        *,
        transport: Transport = http_transport,
        api: str = API,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if _CLIENT_ID.fullmatch(client_id) is None:
            raise IntakeConfigError(f"{client_id!r} is not an App client ID")
        self._client_id = client_id
        self._key = key
        self._transport = transport
        self._api = api.rstrip("/")
        self._clock = clock

    def installation_token(
        self, installation: int, repository_id: int, scope: Scope = Scope.ACTIONS_READ
    ) -> str:
        """A token for one repository and one permission only. Never store or print it."""
        jwt = app_jwt(self._client_id, self._key, int(self._clock()))
        body = _json({"repository_ids": [repository_id], "permissions": scope.permissions})
        response = self._call(
            "POST",
            f"/app/installations/{installation}/access_tokens",
            jwt,
            "the installation token request",
            body=body,
            expect=201,
        )
        return _parse(_Token, response, "the installation token").token

    def run_artifacts(self, token: str, repository: str, run_id: int) -> tuple[Artifact, ...]:
        """The run's artifacts named ``ARTIFACT_NAME``."""
        query = urlencode({"name": ARTIFACT_NAME, "per_page": 100})
        response = self._call(
            "GET",
            f"/repos/{repository}/actions/runs/{run_id}/artifacts?{query}",
            token,
            "the artifact list",
        )
        listed = _parse(_Artifacts, response, "the artifact list")
        return tuple(artifact for artifact in listed.artifacts if artifact.name == ARTIFACT_NAME)

    def download(self, token: str, repository: str, artifact_id: int, limit: int) -> bytes:
        """The artifact's zip, at most ``limit + 1`` bytes, fetched from GitHub's redirect.

        The redirect is followed here, without the token: GitHub sends the archive from
        another host, which must not see it.
        """
        response = self._call(
            "GET",
            f"/repos/{repository}/actions/artifacts/{artifact_id}/zip",
            token,
            "the artifact download",
            expect=302,
        )
        return self._follow(response, "the artifact download", limit)

    def tarball(self, token: str, repository: str, sha: str, limit: int) -> bytes:
        """The commit's gzipped tar archive, at most ``limit + 1`` bytes (ADR 0036).

        As for an artifact, GitHub redirects to another host, which is asked without the token.
        """
        if re.fullmatch(r"[0-9a-f]{40}", sha) is None:
            raise ValueError(f"not a full commit SHA: {sha!r}")
        response = self._call(
            "GET", f"/repos/{repository}/tarball/{sha}", token, "the source archive", expect=302
        )
        return self._follow(response, "the source archive", limit)

    def _follow(self, response: HttpResponse, what: str, limit: int) -> bytes:
        location = response.headers.get("location", "")
        parts = urlsplit(location)
        if parts.scheme != "https" and not (
            parts.scheme == "http" and is_loopback(parts.hostname or "")
        ):
            raise GitHubRefusedError(302, f"{what} (not an https redirect)")
        archive = self._transport("GET", location, {"User-Agent": "orderwitness"}, None, limit)
        if archive.status >= 500 or archive.status == 429:
            raise GitHubUnavailableError(f"the archive host answered {archive.status}")
        if archive.status != 200:
            raise GitHubRefusedError(archive.status, f"{what} from the archive host")
        return archive.body

    def workflow_run(self, token: str, repository: str, run_id: int) -> WorkflowRun:
        """The workflow run as GitHub reports it now, read with an ``actions: read`` token."""
        response = self._call(
            "GET", f"/repos/{repository}/actions/runs/{run_id}", token, "the workflow run"
        )
        return _parse(WorkflowRun, response, "the workflow run")

    def compare(self, token: str, repository: str, branch: str, sha: str) -> Comparison | None:
        """How the commit stands against the branch, or None if there is no such branch.

        Read with a ``contents: read`` token. The branch name is checked before it enters
        the URL (ADR 0043).
        """
        if re.fullmatch(r"[0-9a-f]{40}", sha) is None:
            raise ValueError(f"not a full commit SHA: {sha!r}")
        check_branch_name(branch)
        query = urlencode({"per_page": 1})
        path = f"/repos/{repository}/compare/{quote(branch, safe='/')}...{sha}?{query}"
        try:
            response = self._call("GET", path, token, "the comparison")
        except GitHubRefusedError as error:
            if error.status == 404:
                return None
            raise
        return _parse(Comparison, response, "the comparison")

    def default_branch(self, token: str, repository: str) -> str:
        """The repository's default branch."""
        response = self._call("GET", f"/repos/{repository}", token, "the repository")
        branch = _parse(_RepositoryInfo, response, "the repository").default_branch
        check_branch_name(branch)
        return branch

    def check_runs(self, token: str, repository: str, sha: str) -> tuple[CheckRun, ...]:
        """Every check run named ``CHECK_NAME`` on the commit, completed or not."""
        found: list[CheckRun] = []
        for page in range(1, MAX_CHECK_PAGES + 1):
            query = urlencode(
                {"check_name": CHECK_NAME, "filter": "all", "per_page": 100, "page": page}
            )
            response = self._call(
                "GET",
                f"/repos/{repository}/commits/{sha}/check-runs?{query}",
                token,
                "the check run list",
            )
            listed = _parse(_CheckRuns, response, "the check run list")
            found += listed.check_runs
            if not listed.check_runs or len(found) >= listed.total_count:
                break
        return tuple(run for run in found if run.name == CHECK_NAME and run.head_sha == sha)

    def create_check_run(
        self,
        token: str,
        repository: str,
        *,
        sha: str,
        external_id: str,
        title: str,
        summary: str,
    ) -> CheckRun:
        """Post a completed, neutral check run on the commit and return GitHub's record of it."""
        if len(summary) > MAX_SUMMARY_CHARS:
            raise ValueError(f"a check summary is at most {MAX_SUMMARY_CHARS} characters")
        body = _json(
            {
                "name": CHECK_NAME,
                "head_sha": sha,
                "external_id": external_id,
                "status": "completed",
                "conclusion": CHECK_CONCLUSION,
                "output": {"title": title, "summary": summary},
            }
        )
        response = self._call(
            "POST", f"/repos/{repository}/check-runs", token, "the check run", body=body, expect=201
        )
        made = _parse(CheckRun, response, "the check run")
        if (made.name, made.head_sha, made.external_id) != (CHECK_NAME, sha, external_id):
            raise GitHubRefusedError(201, "the check run (not the one that was posted)")
        return made

    def hook_deliveries(self) -> DeliveryLog:
        """The App's delivery log, newest first, read page by page with its own JWT."""
        found: list[HookDelivery] = []
        query = urlencode({"per_page": 100})
        for _ in range(MAX_DELIVERY_PAGES):
            jwt = app_jwt(self._client_id, self._key, int(self._clock()))
            response = self._call("GET", f"/app/hook/deliveries?{query}", jwt, "the delivery log")
            try:
                found += _HOOK_DELIVERIES.validate_json(response.body)
            except ValidationError as error:
                raise GitHubRefusedError(
                    response.status, "the delivery log (not the expected JSON)"
                ) from error
            try:
                cursor = _next_cursor(response.headers.get("link"))
            except ValueError as error:
                raise GitHubRefusedError(response.status, f"the delivery log ({error})") from error
            if cursor is None:
                return DeliveryLog(tuple(found), complete=True)
            query = urlencode({"per_page": 100, "cursor": cursor})
        return DeliveryLog(tuple(found), complete=False)

    def hook_delivery(self, attempt: int) -> LoggedRequest:
        """One logged attempt's request: its headers and payload, bounded before it is parsed."""
        jwt = app_jwt(self._client_id, self._key, int(self._clock()))
        what = f"logged delivery {attempt}"
        response = self._call(
            "GET", f"/app/hook/deliveries/{int(attempt)}", jwt, what, limit=MAX_LOGGED_BYTES
        )
        if len(response.body) > MAX_LOGGED_BYTES:
            raise GitHubRefusedError(response.status, f"{what} (over {MAX_LOGGED_BYTES} bytes)")
        try:
            request = json.loads(response.body)["request"]
            headers, payload = request["headers"], request["payload"]
        except (ValueError, TypeError, KeyError) as error:
            raise GitHubRefusedError(response.status, f"{what} (not the expected JSON)") from error
        if not isinstance(headers, dict) or not all(
            isinstance(name, str) and isinstance(value, str) for name, value in headers.items()
        ):
            raise GitHubRefusedError(response.status, f"{what} (its headers are not strings)")
        return LoggedRequest(headers, payload)

    def _call(
        self,
        method: str,
        path: str,
        credential: str,
        what: str,
        *,
        body: bytes | None = None,
        expect: int = 200,
        limit: int = MAX_JSON_BYTES,
    ) -> HttpResponse:
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {credential}",
            "User-Agent": "orderwitness",
            "X-GitHub-Api-Version": API_VERSION,
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        response = self._transport(method, self._api + path, headers, body, limit)
        if response.status >= 500 or response.status == 429:
            raise GitHubUnavailableError(f"GitHub answered {response.status} to {what}")
        if response.status != expect:
            raise GitHubRefusedError(response.status, what)
        return response


_BRANCH = re.compile(r"[A-Za-z0-9._+/-]{1,255}")


def check_branch_name(branch: str) -> str:
    """A branch name safe to put in a URL path, or ValueError (ADR 0043).

    Git allows more than this; a branch outside it is not compared, so its check is
    not posted.
    """
    if (
        _BRANCH.fullmatch(branch) is None
        or ".." in branch
        or "//" in branch
        or branch.startswith(("/", "-", "."))
        or branch.endswith(("/", "."))
    ):
        raise ValueError(f"the branch name {branch!r} is not one this tool compares")
    return branch


def _parse[T: _Lenient](model: type[T], response: HttpResponse, what: str) -> T:
    if len(response.body) > MAX_JSON_BYTES:
        raise GitHubRefusedError(response.status, f"{what} (over {MAX_JSON_BYTES} bytes)")
    try:
        return model.model_validate_json(response.body)
    except ValidationError as error:
        raise GitHubRefusedError(response.status, f"{what} (not the expected JSON)") from error


def _next_cursor(link: str | None) -> str | None:
    """The next page's cursor from a ``link`` header, or None on the last page.

    Only the cursor is taken; the URL it came in is never followed.
    """
    for part in (link or "").split(","):
        target, _, params = part.partition(";")
        if 'rel="next"' not in params:
            continue
        cursors = parse_qs(urlsplit(target.strip().strip("<>")).query).get("cursor", [])
        if len(cursors) != 1 or _CURSOR.fullmatch(cursors[0]) is None:
            raise ValueError("the next page's link has no usable cursor")
        return cursors[0]
    return None


def _json(value: Any) -> bytes:
    return json.dumps(value, separators=(",", ":"), sort_keys=True).encode("utf-8")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")
