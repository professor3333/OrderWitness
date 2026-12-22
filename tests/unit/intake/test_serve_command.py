"""`ow serve`: refusals before anything listens, and the line that says where it listens."""

import socket
from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.intake.listener import WebhookServer


def serve_args(files: dict[str, Path], *extra: str) -> list[str]:
    return [
        "serve",
        f"--ledger={files['ledger']}",
        f"--secret-file={files['secret']}",
        f"--allowlist={files['allowlist']}",
        *extra,
    ]


def test_it_says_where_it_listens_and_stops_on_ctrl_c(
    files: dict[str, Path], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(server: WebhookServer, poll_interval: float = 0.5) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(WebhookServer, "serve_forever", interrupted)
    assert main(serve_args(files, "--port=0")) == 0
    first, last = capsys.readouterr().out.splitlines()
    assert first.startswith("listening on http://127.0.0.1:")
    assert first.endswith("/webhook; stop with Ctrl-C")
    assert last == "stopped"
    assert files["ledger"].is_file()


@pytest.mark.parametrize("bind", ["0.0.0.0", "192.168.1.5", "example.org"])  # noqa: S104
def test_an_address_that_is_not_loopback_is_refused_before_anything_is_read(
    files: dict[str, Path], capsys: pytest.CaptureFixture[str], bind: str
) -> None:
    files["secret"].chmod(0o644)
    assert main(serve_args(files, f"--bind={bind}")) == 2
    assert "not a loopback address" in capsys.readouterr().err
    assert not files["ledger"].exists()


def test_a_port_in_use_is_an_input_error(
    files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]
        assert main(serve_args(files, f"--port={port}")) == 2
    assert f"cannot listen on 127.0.0.1 port {port}" in capsys.readouterr().err


def test_a_secret_others_may_read_stops_it(
    files: dict[str, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    files["secret"].chmod(0o604)
    assert main(serve_args(files, "--port=0")) == 2
    assert "only its owner may read" in capsys.readouterr().err
