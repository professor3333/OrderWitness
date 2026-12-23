"""Pulling deliveries from the App's own delivery log, so that nothing listens (ADR 0042).

GitHub keeps every delivery an App was sent for three days, arrived or not, and gives the
request back to the App: its headers, and its payload as parsed JSON. A pull serializes the
payload compactly, keeps those bytes only if their HMAC under the webhook secret is the
logged signature, and gives them with the logged headers to ``receive``, the function the
listener calls. The delivery ID is the same, so a ledger fed both ways answers each once.
"""

from __future__ import annotations

import hmac
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from orderwitness.intake.github import GitHubApp, HookDelivery
from orderwitness.intake.webhook import (
    DELIVERY,
    SIGNATURE,
    Allowlist,
    Answer,
    receive,
    signature_of,
)
from orderwitness.ledger.records import IntakeCode
from orderwitness.ledger.store import Ledger

NOT_SIGNED_BYTES = "the logged payload does not serialize back to the bytes its signature covers"


@dataclass(frozen=True)
class Pulled:
    """One delivery taken from the log, and how intake answered it."""

    delivery_id: str
    event: str
    answer: Answer


@dataclass(frozen=True)
class PullReport:
    attempts: int
    """Attempts listed in the log; a redelivery is another attempt of the same delivery."""
    skipped: int
    """Deliveries not asked for: stored before, pings, or naming no installation."""
    complete: bool
    """False if the log was longer than the client reads, so its oldest attempts were not seen."""
    pulled: tuple[Pulled, ...]


def signed_body(payload: Any, signature: str | None, secret: bytes) -> bytes | None:
    """The compact serialization of ``payload`` whose HMAC is ``signature``, if there is one.

    JSON's default escaping of non-ASCII characters is tried first, then none.
    """
    if signature is None:
        return None
    for escaped in (True, False):
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=escaped).encode("utf-8")
        if hmac.compare_digest(signature_of(secret, body), signature):
            return body
    return None


def pull_deliveries(
    ledger: Ledger, app: GitHubApp, *, secret: bytes, allowlist: Allowlist
) -> Iterator[Pulled | PullReport]:
    """Pull each logged delivery the ledger has not stored, oldest first, then report.

    Each delivery is yielded as soon as intake has answered it, so that an outage part way
    leaves every earlier answer stored and shown. The last item is the report.
    """
    log = app.hook_deliveries()
    pulled: list[Pulled] = []
    skipped = 0
    for first in _earliest_attempts(log.deliveries):
        if _not_wanted(ledger, first):
            skipped += 1
            continue
        logged = app.hook_delivery(first.id)
        item = Pulled(
            first.guid,
            first.event,
            _answer(ledger, first, logged.headers, logged.payload, secret, allowlist),
        )
        pulled.append(item)
        yield item
    yield PullReport(len(log.deliveries), skipped, log.complete, tuple(pulled))


def _not_wanted(ledger: Ledger, listed: HookDelivery) -> bool:
    """A ping or a delivery naming no installation is never stored; a stored one is done."""
    if listed.event == "ping" or listed.installation_id is None:
        return True
    return ledger.delivery(listed.installation_id, listed.guid) is not None


def _earliest_attempts(attempts: tuple[HookDelivery, ...]) -> list[HookDelivery]:
    """Each delivery's first logged attempt, in the order GitHub delivered them.

    GitHub's attempt IDs rise with the time of delivery. ``delivered_at`` is not compared:
    its fractional seconds have a varying number of digits, so as text it can sort wrongly.
    """
    first: dict[str, HookDelivery] = {}
    for attempt in attempts:
        if attempt.guid not in first or attempt.id < first[attempt.guid].id:
            first[attempt.guid] = attempt
    return sorted(first.values(), key=lambda attempt: attempt.id)


def _answer(
    ledger: Ledger,
    listed: HookDelivery,
    headers: Mapping[str, str],
    payload: Any,
    secret: bytes,
    allowlist: Allowlist,
) -> Answer:
    named = {name.lower(): value for name, value in headers.items()}
    if named.get(DELIVERY) != listed.guid:
        reason = "the logged request's delivery ID is not the one the log lists"
        return Answer(IntakeCode.BAD_DELIVERY_ID, reason, None)
    body = signed_body(payload, named.get(SIGNATURE), secret)
    if body is None:
        return Answer(IntakeCode.BAD_SIGNATURE, NOT_SIGNED_BYTES, None)
    return receive(ledger, headers, body, secret=secret, allowlist=allowlist)
