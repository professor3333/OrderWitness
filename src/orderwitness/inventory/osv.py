"""Ask OSV which advisories affect each package, in batches, with no credentials.

Only public package names, ecosystems and versions are sent. The answers are checked
against strict models before use, as any data from the network is.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from orderwitness import __version__
from orderwitness.inventory.document import Package

QUERY_BATCH = "https://api.osv.dev/v1/querybatch"
BATCH_SIZE = 1000
"""The most queries OSV accepts in one batch."""
MAX_PAGES = 20
"""How many follow-up pages one package may take before the scan gives up on it."""
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
TIMEOUT_S = 60.0

Transport = Callable[[str, bytes], bytes]
"""Posts a JSON body to a URL and returns the response body."""


class OsvError(Exception):
    """OSV could not be asked, or answered something that is not an OSV answer."""


@dataclass(frozen=True, order=True)
class Advisory:
    id: str
    modified: str


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class _Vulnerability(_Strict):
    id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,99}$")]
    modified: Annotated[str, StringConstraints(pattern=r"^[0-9T:.+Z-]{10,40}$")]


class _Result(_Strict):
    vulns: tuple[_Vulnerability, ...] = ()
    next_page_token: Annotated[str, StringConstraints(max_length=4096)] | None = None


class _Answer(_Strict):
    results: tuple[_Result, ...] = Field(max_length=BATCH_SIZE)


def http_transport(url: str, body: bytes) -> bytes:
    request = urllib.request.Request(  # noqa: S310 - a fixed https URL
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": f"orderwitness/{__version__}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
            data: bytes = response.read(MAX_RESPONSE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError) as error:
        raise OsvError(f"OSV could not be reached: {error}") from error
    if len(data) > MAX_RESPONSE_BYTES:
        raise OsvError("OSV's answer is larger than this client reads")
    return data


def _query(package: Package, page_token: str | None) -> dict[str, object]:
    query: dict[str, object] = {
        "package": {"name": package.name, "ecosystem": package.ecosystem},
        "version": package.version,
    }
    if page_token is not None:
        query["page_token"] = page_token
    return query


def _ask(
    transport: Transport, queries: Sequence[tuple[Package, str | None]]
) -> tuple[_Result, ...]:
    body = json.dumps({"queries": [_query(package, token) for package, token in queries]})
    try:
        answer = _Answer.model_validate_json(transport(QUERY_BATCH, body.encode()))
    except ValidationError as error:
        raise OsvError(
            f"OSV answered something unexpected: {error.error_count()} errors"
        ) from error
    if len(answer.results) != len(queries):
        raise OsvError(f"OSV answered {len(answer.results)} of {len(queries)} queries")
    return answer.results


def advisories(
    packages: Sequence[Package], transport: Transport = http_transport
) -> dict[Package, tuple[Advisory, ...]]:
    """Every advisory OSV lists for each package, sorted, following its result pages."""
    found: dict[Package, set[Advisory]] = {package: set() for package in packages}
    pending: list[tuple[Package, str | None]] = [(package, None) for package in found]
    pages = dict.fromkeys(found, 0)
    while pending:
        batch, pending = pending[:BATCH_SIZE], pending[BATCH_SIZE:]
        for (package, _), result in zip(batch, _ask(transport, batch), strict=True):
            found[package].update(Advisory(v.id, v.modified) for v in result.vulns)
            if result.next_page_token is not None:
                pages[package] += 1
                if pages[package] > MAX_PAGES:
                    raise OsvError(f"{package.name} {package.version} has too many result pages")
                pending.append((package, result.next_page_token))
    return {package: tuple(sorted(found[package])) for package in found}
