"""Pulling logged deliveries: judged as the listener judges them, once each (ADR 0042)."""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness.intake.github import GitHubApp, GitHubUnavailableError, HttpResponse
from orderwitness.intake.pull import NOT_SIGNED_BYTES, Pulled, PullReport, pull_deliveries
from orderwitness.intake.webhook import Allowlist, receive, signature_of
from orderwitness.ledger.records import DeliveryAnswer, IntakeCode
from orderwitness.ledger.store import Ledger
from tests.unit.intake.test_webhook import ALLOWED, DELIVERY, INSTALLATION, OTHER_DELIVERY, payload
from tests.unit.ledger.helpers import FakeClock

LOG = "/app/hook/deliveries"
THIRD_DELIVERY = "f0e1d2c3-b4a5-4697-8899-aabbccddee11"


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def secret() -> bytes:
    return secrets.token_hex(32).encode()


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger.open(tmp_path / "ledger.db", clock=FakeClock()) as opened:
        yield opened


def compact(body: Any, *, escaped: bool = True) -> bytes:
    return json.dumps(body, separators=(",", ":"), ensure_ascii=escaped).encode()


@dataclass
class Logged:
    """One attempt as GitHub logs it, signed over the bytes it was sent as."""

    attempt: int
    guid: str
    body: dict[str, Any]
    sent: bytes
    secret: bytes
    event: str = "workflow_run"
    installation: int | None = INSTALLATION
    header_guid: str | None = None

    def listed(self) -> dict[str, Any]:
        return {
            "id": self.attempt,
            "guid": self.guid,
            "event": self.event,
            "delivered_at": f"2026-12-23T04:{self.attempt:02d}:00Z",
            "redelivery": False,
            "installation_id": self.installation,
            "status_code": 502,
        }

    def detail(self) -> dict[str, Any]:
        headers = {
            "Accept": "*/*",
            "X-Github-Event": self.event,
            "X-Github-Delivery": self.header_guid or self.guid,
            "X-Hub-Signature-256": signature_of(self.secret, self.sent),
        }
        return {"id": self.attempt, "request": {"headers": headers, "payload": self.body}}


@dataclass
class DeliveryLog:
    """A stand-in for GitHub's delivery log, newest attempt first, keeping each request's path."""

    attempts: list[Logged]
    outage_at: int | None = None
    """The attempt whose detail GitHub fails to give, or 0 for the list itself."""
    paths: list[str] = field(default_factory=list)

    def __call__(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
    ) -> HttpResponse:
        path = url.removeprefix("https://api.github.com")
        self.paths.append(path)
        if path.startswith(f"{LOG}?"):
            if self.outage_at == 0:
                return HttpResponse(503, {}, b"")
            listed = [a.listed() for a in sorted(self.attempts, key=lambda a: -a.attempt)]
            return HttpResponse(200, {}, json.dumps(listed).encode())
        attempt = int(path.removeprefix(f"{LOG}/"))
        if attempt == self.outage_at:
            return HttpResponse(503, {}, b"")
        logged = next(a for a in self.attempts if a.attempt == attempt)
        return HttpResponse(200, {}, json.dumps(logged.detail()).encode())

    def details(self) -> list[int]:
        return [int(p.removeprefix(f"{LOG}/")) for p in self.paths if not p.startswith(f"{LOG}?")]


def failed_run(secret: bytes, attempt: int, guid: str = DELIVERY, **changes: Any) -> Logged:
    body = payload(**changes)
    return Logged(attempt, guid, body, compact(body), secret)


def pull(
    ledger: Ledger,
    key: rsa.RSAPrivateKey,
    log: DeliveryLog,
    secret: bytes,
    allowlist: Allowlist = ALLOWED,
) -> PullReport:
    app = GitHubApp("Iv23liOrderWitness", key, transport=log, clock=lambda: 1_800_000_000.0)
    items = list(pull_deliveries(ledger, app, secret=secret, allowlist=allowlist))
    report = items.pop()
    assert isinstance(report, PullReport)
    assert all(isinstance(item, Pulled) for item in items)
    assert tuple(items) == report.pulled
    return report


def test_a_failed_run_never_received_is_recorded_as_the_listener_would_have(
    tmp_path: Path, ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    logged = failed_run(secret, 1)
    report = pull(ledger, key, DeliveryLog([logged]), secret)
    (pulled,) = report.pulled
    assert (pulled.delivery_id, pulled.answer.code) == (DELIVERY, IntakeCode.RECORDED)
    with Ledger.open(tmp_path / "heard.db", clock=FakeClock()) as heard:
        headers = logged.detail()["request"]["headers"]
        listened = receive(heard, headers, logged.sent, secret=secret, allowlist=ALLOWED)
        assert listened.delivery is not None
        assert pulled.answer.delivery is not None
        assert listened.delivery == pulled.answer.delivery
    stored = ledger.delivery(INSTALLATION, DELIVERY)
    assert stored is not None
    assert stored.body_sha256 == hashlib.sha256(logged.sent).hexdigest()


def test_a_delivery_the_listener_stored_is_not_asked_for(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    logged = failed_run(secret, 1)
    receive(
        ledger, logged.detail()["request"]["headers"], logged.sent, secret=secret, allowlist=ALLOWED
    )
    log = DeliveryLog([logged])
    report = pull(ledger, key, log, secret)
    assert (report.pulled, report.skipped, log.details()) == ((), 1, [])


def test_a_second_pull_asks_only_for_what_is_new(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    log = DeliveryLog([failed_run(secret, 1)])
    assert len(pull(ledger, key, log, secret).pulled) == 1
    log.attempts.append(failed_run(secret, 2, OTHER_DELIVERY, run={"id": 78}))
    log.paths.clear()
    report = pull(ledger, key, log, secret)
    assert [p.delivery_id for p in report.pulled] == [OTHER_DELIVERY]
    assert (report.attempts, report.skipped, log.details()) == (2, 1, [2])


def test_a_redelivered_delivery_is_taken_once_from_its_first_attempt(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    first = failed_run(secret, 3)
    again = failed_run(secret, 9)
    log = DeliveryLog([again, first])
    report = pull(ledger, key, log, secret)
    assert (report.attempts, len(report.pulled), log.details()) == (2, 1, [3])


def test_deliveries_are_pulled_oldest_first(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    log = DeliveryLog(
        [
            failed_run(secret, 5, THIRD_DELIVERY, run={"id": 80}),
            failed_run(secret, 1, DELIVERY),
            failed_run(secret, 3, OTHER_DELIVERY, run={"id": 79}),
        ]
    )
    report = pull(ledger, key, log, secret)
    assert [p.delivery_id for p in report.pulled] == [DELIVERY, OTHER_DELIVERY, THIRD_DELIVERY]
    assert [d.delivery_id for d in ledger.deliveries()] == [
        DELIVERY,
        OTHER_DELIVERY,
        THIRD_DELIVERY,
    ]


def test_the_order_is_by_attempt_id_not_by_the_delivery_time_as_text(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    """GitHub writes fractional seconds with as many digits as it likes: 07Z sorts after 07.5Z."""
    earlier = failed_run(secret, 1, DELIVERY)
    later = failed_run(secret, 2, OTHER_DELIVERY, run={"id": 78})
    log = DeliveryLog([earlier, later])
    times = {1: "2026-12-23T04:00:07Z", 2: "2026-12-23T04:00:07.5Z"}
    listed = log.__call__

    def with_times(
        method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
    ) -> HttpResponse:
        answer = listed(method, url, headers, body, limit)
        if not url.endswith(f"{LOG}?per_page=100"):
            return answer
        items = json.loads(answer.body)
        for item in items:
            item["delivered_at"] = times[item["id"]]
        return HttpResponse(answer.status, answer.headers, json.dumps(items).encode())

    app = GitHubApp("Iv23liOrderWitness", key, transport=with_times, clock=lambda: 1.8e9)
    pulled = list(pull_deliveries(ledger, app, secret=secret, allowlist=ALLOWED))
    assert [p.delivery_id for p in pulled if isinstance(p, Pulled)] == [DELIVERY, OTHER_DELIVERY]


def test_pings_and_deliveries_naming_no_installation_are_not_asked_for(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    ping = Logged(1, DELIVERY, {"zen": "z"}, compact({"zen": "z"}), secret, event="ping")
    anonymous = failed_run(secret, 2, OTHER_DELIVERY)
    anonymous.installation = None
    log = DeliveryLog([ping, anonymous])
    report = pull(ledger, key, log, secret)
    assert (report.pulled, report.skipped, log.details()) == ((), 2, [])


@pytest.mark.parametrize("escaped", [True, False])
def test_a_payload_with_non_ascii_text_is_accepted_however_it_was_escaped(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes, escaped: bool
) -> None:
    body = payload(run={"display_title": "Café ✓"})
    logged = Logged(1, DELIVERY, body, compact(body, escaped=escaped), secret)
    (pulled,) = pull(ledger, key, DeliveryLog([logged]), secret).pulled
    assert pulled.answer.code is IntakeCode.RECORDED
    stored = ledger.delivery(INSTALLATION, DELIVERY)
    assert stored is not None
    assert stored.body_sha256 == hashlib.sha256(logged.sent).hexdigest()


def test_a_payload_that_was_signed_as_other_bytes_is_refused_and_not_stored(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    body = payload()
    logged = Logged(1, DELIVERY, body, json.dumps(body, indent=2).encode(), secret)
    (pulled,) = pull(ledger, key, DeliveryLog([logged]), secret).pulled
    assert (pulled.answer.code, pulled.answer.reason) == (
        IntakeCode.BAD_SIGNATURE,
        NOT_SIGNED_BYTES,
    )
    assert pulled.answer.answer is DeliveryAnswer.REFUSED
    assert ledger.deliveries() == ()


def test_a_delivery_signed_with_another_secret_is_refused_and_not_stored(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    logged = failed_run(b"another secret", 1)
    (pulled,) = pull(ledger, key, DeliveryLog([logged]), secret).pulled
    assert pulled.answer.code is IntakeCode.BAD_SIGNATURE
    assert ledger.deliveries() == ()


def test_a_logged_request_naming_another_delivery_is_refused(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    logged = failed_run(secret, 1)
    logged.header_guid = OTHER_DELIVERY
    (pulled,) = pull(ledger, key, DeliveryLog([logged]), secret).pulled
    assert pulled.answer.code is IntakeCode.BAD_DELIVERY_ID
    assert ledger.deliveries() == ()


def test_another_installation_s_delivery_is_refused_and_kept_for_the_audit(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    logged = failed_run(secret, 1, installation={"id": INSTALLATION + 1})
    logged.installation = INSTALLATION + 1
    (pulled,) = pull(ledger, key, DeliveryLog([logged]), secret).pulled
    assert pulled.answer.code is IntakeCode.NOT_ALLOWED
    assert [d.code for d in ledger.deliveries()] == [IntakeCode.NOT_ALLOWED]


def test_an_outage_part_way_keeps_what_was_pulled_and_the_next_pull_goes_on(
    ledger: Ledger, key: rsa.RSAPrivateKey, secret: bytes
) -> None:
    log = DeliveryLog(
        [failed_run(secret, 1), failed_run(secret, 2, OTHER_DELIVERY, run={"id": 78})],
        outage_at=2,
    )
    app = GitHubApp("Iv23liOrderWitness", key, transport=log, clock=lambda: 1_800_000_000.0)
    seen: list[Pulled | PullReport] = []
    with pytest.raises(GitHubUnavailableError):
        seen.extend(pull_deliveries(ledger, app, secret=secret, allowlist=ALLOWED))
    assert [item.delivery_id for item in seen if isinstance(item, Pulled)] == [DELIVERY]
    assert [d.delivery_id for d in ledger.deliveries()] == [DELIVERY]
    log.outage_at = None
    report = pull(ledger, key, log, secret)
    assert [p.delivery_id for p in report.pulled] == [OTHER_DELIVERY]
