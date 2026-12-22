"""The webhook listener: one ``POST /webhook`` at a time, on a loopback address (ADR 0032).

Each delivery is judged by :func:`orderwitness.intake.webhook.receive`, which stores the answer
before the status code is sent. The response carries the status code and nothing else.
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer

from orderwitness.intake.webhook import (
    DELIVERY,
    EVENT,
    MAX_BODY_BYTES,
    SIGNATURE,
    Allowlist,
    describe_answer,
    receive,
)
from orderwitness.ledger.store import Ledger

PATH = "/webhook"
TIMEOUT_S = 10
"""A connection that stalls longer is closed. GitHub expects an answer within 10 seconds."""

LOOPBACK_NAMES = frozenset({"localhost"})


class ListenerConfigError(ValueError):
    """The listener cannot start as asked."""


def is_loopback(host: str) -> bool:
    if host in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class WebhookServer(HTTPServer):
    """An HTTP server that answers deliveries from one ledger, one request at a time."""

    def __init__(
        self,
        address: tuple[str, int],
        ledger: Ledger,
        *,
        secret: bytes,
        allowlist: Allowlist,
        report: Callable[[str], None],
    ) -> None:
        host = address[0]
        if not is_loopback(host):
            raise ListenerConfigError(
                f"the listener binds a loopback address only, not {host}; "
                "forward to it with a tunnel or a reverse proxy"
            )
        self.ledger = ledger
        self.secret = secret
        self.allowlist = allowlist
        self.report = report
        if ":" in host:
            self.address_family = socket.AF_INET6
        super().__init__(address, _Handler)


class _Handler(BaseHTTPRequestHandler):
    server: WebhookServer
    server_version = "webhook"
    sys_version = ""
    timeout = TIMEOUT_S
    protocol_version = "HTTP/1.0"

    def do_POST(self) -> None:
        if self.path != PATH:
            self._answer(404)
            return
        for name in (EVENT, DELIVERY, SIGNATURE):
            if len(self.headers.get_all(name) or []) > 1:
                self.server.report(f"refused (400): the {name} header is repeated; nothing stored")
                self._answer(400)
                return
        length = self.headers.get("Content-Length", "")
        if not length.isdigit():
            self._answer(411)
            return
        if int(length) > MAX_BODY_BYTES:
            self.server.report(f"refused (413): a body of {length} bytes; nothing read")
            self._answer(413)
            return
        body = self.rfile.read(int(length))
        if len(body) != int(length):
            self._answer(400)
            return
        headers = {name: value for name, value in self.headers.items()}
        answer = receive(
            self.server.ledger,
            headers,
            body,
            secret=self.server.secret,
            allowlist=self.server.allowlist,
        )
        self.server.report(describe_answer(answer))
        self._answer(answer.status)

    def do_GET(self) -> None:
        self._not_allowed()

    def do_PUT(self) -> None:
        self._not_allowed()

    def do_DELETE(self) -> None:
        self._not_allowed()

    def do_HEAD(self) -> None:
        self._not_allowed()

    def _not_allowed(self) -> None:
        self._answer(405 if self.path == PATH else 404)

    def _answer(self, status: int) -> None:
        self.send_response_only(status)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        """Say nothing about requests here: each delivery's answer is reported on its own."""
