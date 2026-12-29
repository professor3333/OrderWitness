"""A system lock names exact archives, for both architectures, and nothing else gets through."""

from collections.abc import Sequence
from pathlib import Path

import pytest

import orderwitness.curation.cli as curation_cli
from orderwitness.curation.system_lock import (
    Archive,
    SystemLockError,
    lock_packages,
    parse_lock,
    parse_uris,
)

BASE = "python:3.7-slim@sha256:" + "1" * 64
WHEN = "20230801T000000Z"
POOL = f"debian/{WHEN}/pool/main"


def printed(name: str, architecture: str, digit: str) -> str:
    file = f"{name}_1%3a2.39.2-1.1%2bb1_{architecture}.deb"
    url = f"https://snapshot.debian.org/archive/{POOL}/{name[0]}/{name}/{file}"
    return f"'{url}' {file} 7000 SHA256:{digit * 64}\n"


class Engine:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv: Sequence[str]) -> str:
        self.calls.append(list(argv))
        machine = argv[3].removeprefix("--platform=linux/")
        return printed("git", machine, "a") + printed("git-man", "all", "b")


def test_a_lock_holds_each_architecture_s_archives_and_a_shared_one_once() -> None:
    engine = Engine()
    text = lock_packages(BASE, WHEN, ["git"], run=engine)
    paths = [archive.path.rsplit("/", 1)[1] for archive in parse_lock(text)]
    assert paths == [
        "git-man_1%3a2.39.2-1.1%2bb1_all.deb",
        "git_1%3a2.39.2-1.1%2bb1_amd64.deb",
        "git_1%3a2.39.2-1.1%2bb1_arm64.deb",
    ]
    assert f"# Base: {BASE}" in text
    assert f"# Snapshot: {WHEN}" in text
    assert [call[-2:] for call in engine.calls] == [["sh", "git"]] * 2


@pytest.mark.parametrize(
    ("base", "snapshot", "packages", "message"),
    [
        ("python:3.7-slim", WHEN, ["git"], "pinned by digest"),
        (BASE, "2023-08-01", ["git"], "snapshot time"),
        (BASE, WHEN, ["--allow-unauthenticated"], "package name"),
        (BASE, WHEN, ["git; id"], "package name"),
        (BASE, WHEN, [], "package name"),
    ],
)
def test_loose_inputs_are_refused_before_anything_runs(
    base: str, snapshot: str, packages: list[str], message: str
) -> None:
    engine = Engine()
    with pytest.raises(SystemLockError, match=message):
        lock_packages(base, snapshot, packages, run=engine)
    assert engine.calls == []


@pytest.mark.parametrize(
    "line",
    [
        printed("git", "arm64", "a").replace("SHA256", "MD5Sum"),
        printed("git", "arm64", "a").replace("snapshot.debian.org", "example.invalid"),
        "E: Unable to locate package git",
    ],
)
def test_an_archive_without_a_snapshot_path_or_a_sha256_is_refused(line: str) -> None:
    with pytest.raises(SystemLockError):
        parse_uris(line)


@pytest.mark.parametrize(
    "path",
    [
        f"{POOL}/../../../../evil_1_all.deb",
        f"{POOL}/g/git/git_1_riscv64.deb",
        "debian/pool/main/g/git/git_1_all.deb",
        f"https://example.invalid/{POOL}/g/git/git_1_all.deb",
    ],
)
def test_a_path_outside_the_dated_pool_is_refused(path: str) -> None:
    with pytest.raises(SystemLockError, match="snapshot archive path"):
        Archive(path=path, sha256="a" * 64)


def test_a_lock_line_that_is_not_an_archive_or_is_repeated_is_refused() -> None:
    line = f"{'a' * 64}  {POOL}/g/git/git_1_all.deb\n"
    assert len(parse_lock("# a comment\n\n" + line)) == 1
    with pytest.raises(SystemLockError, match="not a lock line"):
        parse_lock("git\n")
    with pytest.raises(SystemLockError, match="twice"):
        parse_lock(line * 2)


def test_a_base_that_already_has_the_packages_needs_no_lock() -> None:
    with pytest.raises(SystemLockError, match="already has"):
        lock_packages(BASE, WHEN, ["git"], run=lambda _argv: "")


def test_the_command_writes_the_lock_or_says_why_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    text = lock_packages(BASE, WHEN, ["git"], run=Engine())
    monkeypatch.setattr(curation_cli, "lock_packages", lambda *_args: text)
    out = tmp_path / "system.lock"
    command = ["system-lock", "git", "--snapshot", WHEN, "--out", str(out), "--base"]
    assert curation_cli.main([*command, BASE]) == 0
    assert out.read_text() == text
    assert "3 archives" in capsys.readouterr().out
    monkeypatch.undo()
    assert curation_cli.main([*command, "python:3.7-slim"]) == 2
    assert "pinned by digest" in capsys.readouterr().err
