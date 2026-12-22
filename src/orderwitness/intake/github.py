"""The GitHub App calls a fetch needs, and nothing else (ADR 0034).

An App JWT is signed for each fetch and exchanged for an installation token
limited to one repository and ``actions: read``. The token lives only in
memory. Responses are bounded before they are read, redirects are never
followed with credentials, and every response that names a run is checked by
the caller against the stored delivery.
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
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from orderwitness.intake.listener import is_loopback
from orderwitness.intake.webhook import IntakeConfigError, read_private

API = "https://api.github.com"
API_VERSION = "2026-03-10"
"""The REST API version GitHub's documentation gave on 2026-12-22."""
ARTIFACT_NAME = "orderwitness-events"
TIMEOUT_S = 30
MAX_JSON_BYTES = 1024 * 1024
JWT_BACKDATE_S = 60
"""GitHub recommends ``iat`` 60 seconds in the past, for clock drift."""
JWT_LIFETIME_S = 9 * 60
"""Under GitHub's 10-minute maximum, counted from now."""
_CLIENT_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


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


class _Token(_Lenient):
    token: str = Field(min_length=1, max_length=4096, pattern=r"^[\x21-\x7e]+$")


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

    def installation_token(self, installation: int, repository_id: int) -> str:
        """A token for one repository with ``actions: read`` only. Never store or print it."""
        jwt = app_jwt(self._client_id, self._key, int(self._clock()))
        body = _json({"repository_ids": [repository_id], "permissions": {"actions": "read"}})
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
        location = response.headers.get("location", "")
        parts = urlsplit(location)
        if parts.scheme != "https" and not (
            parts.scheme == "http" and is_loopback(parts.hostname or "")
        ):
            raise GitHubRefusedError(302, "the artifact download (not an https redirect)")
        archive = self._transport("GET", location, {"User-Agent": "orderwitness"}, None, limit)
        if archive.status >= 500 or archive.status == 429:
            raise GitHubUnavailableError(f"the archive host answered {archive.status}")
        if archive.status != 200:
            raise GitHubRefusedError(archive.status, "the archive download")
        return archive.body

    def _call(
        self,
        method: str,
        path: str,
        credential: str,
        what: str,
        *,
        body: bytes | None = None,
        expect: int = 200,
    ) -> HttpResponse:
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {credential}",
            "User-Agent": "orderwitness",
            "X-GitHub-Api-Version": API_VERSION,
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        response = self._transport(method, self._api + path, headers, body, MAX_JSON_BYTES)
        if response.status >= 500 or response.status == 429:
            raise GitHubUnavailableError(f"GitHub answered {response.status} to {what}")
        if response.status != expect:
            raise GitHubRefusedError(response.status, what)
        return response


def _parse[T: _Lenient](model: type[T], response: HttpResponse, what: str) -> T:
    if len(response.body) > MAX_JSON_BYTES:
        raise GitHubRefusedError(response.status, f"{what} (over {MAX_JSON_BYTES} bytes)")
    try:
        return model.model_validate_json(response.body)
    except ValidationError as error:
        raise GitHubRefusedError(response.status, f"{what} (not the expected JSON)") from error


def _json(value: Any) -> bytes:
    return json.dumps(value, separators=(",", ":"), sort_keys=True).encode("utf-8")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")
