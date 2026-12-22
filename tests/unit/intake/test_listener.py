"""The webhook listener on a loopback port: bounded requests, one status code, nothing else."""

import http.client
import json
import queue
import secrets
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from orderwitness.intake import listener
from orderwitness.intake.listener import (
    ListenerConfigError,
    WebhookServer,
    is_loopback,
)
from orderwitness.intake.webhook import MAX_BODY_BYTES, signature_of
from orderwitness.ledger.records import IntakeCode
from orderwitness.ledger.store import Ledger
from tests.unit.intake.test_webhook import ALLOWED, DELIVERY, payload
from tests.unit.ledger.helpers import FakeClock


@dataclass
class Listening:
    port: int
    secret: bytes
    ledger: Path
    lines: list[str] = field(default_factory=list)

    def post(
        self, body: bytes, *, path: str = "/webhook", signed: bool = True, **extra: str
    ) -> http.client.HTTPResponse:
        headers = {
            "X-GitHub-Event": "workflow_run",
            "X-GitHub-Delivery": DELIVERY,
            "X-Hub-Signature-256": signature_of(self.secret if signed else b"wrong", body),
            "Content-Type": "application/json",
        } | extra
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("POST", path, body=body, headers=headers)
        return connection.getresponse()

    def raw(self, request: bytes) -> bytes:
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(request)
            return sock.recv(4096)

    def stored(self) -> list[IntakeCode]:
        with Ledger.read(self.ledger) as ledger:
            return [delivery.code for delivery in ledger.deliveries()]


@contextmanager
def listening(tmp_path: Path) -> Iterator[Listening]:
    secret = secrets.token_hex(32).encode()
    path = tmp_path / "ledger.db"
    started: queue.Queue[WebhookServer] = queue.Queue()
    lines: list[str] = []

    def serve() -> None:
        with Ledger.open(path, clock=FakeClock()) as ledger:
            server = WebhookServer(
                ("127.0.0.1", 0), ledger, secret=secret, allowlist=ALLOWED, report=lines.append
            )
            started.put(server)
            server.serve_forever(poll_interval=0.05)
            server.server_close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    server = started.get(timeout=5)
    try:
        yield Listening(server.server_address[1], secret, path, lines)
    finally:
        server.shutdown()
        thread.join(timeout=5)


BODY = json.dumps(payload()).encode()


def test_a_signed_failed_run_gets_202_with_nothing_else_and_is_stored(tmp_path: Path) -> None:
    with listening(tmp_path) as live:
        response = live.post(BODY)
        assert response.status == 202
        assert response.read() == b""
        assert response.getheader("Server") is None
        again = live.post(BODY)
        assert again.status == 202
    assert live.stored() == [IntakeCode.RECORDED]
    assert live.lines == [
        f"delivery {DELIVERY}: recorded (202): run 77 failed",
        f"delivery {DELIVERY}: recorded (202), as first answered: run 77 failed",
    ]


def test_a_forged_delivery_gets_401_and_nothing_is_stored(tmp_path: Path) -> None:
    with listening(tmp_path) as live:
        assert live.post(BODY, signed=False).status == 401
    assert live.stored() == []
    assert live.lines[0].startswith("a delivery: refused, bad_signature (401)")
    assert live.lines[0].endswith("; nothing stored")


def test_only_post_to_the_webhook_path_is_served(tmp_path: Path) -> None:
    with listening(tmp_path) as live:
        assert live.post(BODY, path="/other").status == 404
        for method in ("GET", "PUT", "DELETE", "HEAD"):
            connection = http.client.HTTPConnection("127.0.0.1", live.port, timeout=5)
            connection.request(method, "/webhook")
            assert connection.getresponse().status == 405
    assert live.stored() == []


def test_an_oversized_body_is_refused_before_it_is_read(tmp_path: Path) -> None:
    with listening(tmp_path) as live:
        head = (
            b"POST /webhook HTTP/1.1\r\nHost: x\r\nContent-Length: "
            + str(MAX_BODY_BYTES + 1).encode()
            + b"\r\n\r\n"
        )
        assert live.raw(head).startswith(b"HTTP/1.0 413")
    assert live.stored() == []
    assert live.lines == [f"refused (413): a body of {MAX_BODY_BYTES + 1} bytes; nothing read"]


def test_a_request_without_a_length_gets_411(tmp_path: Path) -> None:
    with listening(tmp_path) as live:
        assert live.raw(b"POST /webhook HTTP/1.1\r\nHost: x\r\n\r\n").startswith(b"HTTP/1.0 411")
    assert live.stored() == []


def test_a_repeated_intake_header_gets_400_and_nothing_is_judged(tmp_path: Path) -> None:
    with listening(tmp_path) as live:
        signature = signature_of(live.secret, BODY).encode()
        request = (
            b"POST /webhook HTTP/1.1\r\nHost: x\r\nX-GitHub-Event: workflow_run\r\n"
            b"X-GitHub-Delivery: " + DELIVERY.encode() + b"\r\n"
            b"X-Hub-Signature-256: " + signature + b"\r\n"
            b"X-Hub-Signature-256: " + signature + b"\r\n"
            b"Content-Length: " + str(len(BODY)).encode() + b"\r\n\r\n" + BODY
        )
        assert live.raw(request).startswith(b"HTTP/1.0 400")
    assert live.stored() == []


def test_a_stalled_connection_is_closed_and_the_next_delivery_is_served(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(listener._Handler, "timeout", 0.3)
    with listening(tmp_path) as live:
        with socket.create_connection(("127.0.0.1", live.port), timeout=5) as stalled:
            stalled.sendall(b"POST /webhook HTTP/1.1\r\nContent-Length: 10\r\n\r\nabc")
            assert stalled.recv(4096) == b""
        assert live.post(BODY).status == 202
    assert live.stored() == [IntakeCode.RECORDED]


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.5", "example.org", "::"])  # noqa: S104
def test_the_listener_binds_a_loopback_address_only(tmp_path: Path, host: str) -> None:
    with (
        Ledger.open(tmp_path / "ledger.db", clock=FakeClock()) as ledger,
        pytest.raises(ListenerConfigError, match="loopback address only"),
    ):
        WebhookServer((host, 0), ledger, secret=b"s", allowlist=ALLOWED, report=print)


def test_loopback_addresses_are_recognised() -> None:
    assert all(is_loopback(host) for host in ("127.0.0.1", "127.0.0.2", "::1", "localhost"))
    assert not any(is_loopback(host) for host in ("0.0.0.0", "::", "10.0.0.1", "local"))  # noqa: S104
