"""Snapshots of a captured delivery's commit: the right commit, bounded, contained, read-only."""

import gzip
import io
import json
import stat
import tarfile
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from orderwitness.intake import snapshot as snapshots
from orderwitness.intake.fetch import SkippedError
from orderwitness.intake.github import API, GitHubApp, GitHubUnavailableError, HttpResponse
from orderwitness.intake.snapshot import (
    ArchiveError,
    restore_tree,
    snapshot_commit,
    snapshot_root,
    unpack,
)
from orderwitness.intake.webhook import Allowlist
from orderwitness.ledger.records import SnapshotCode
from orderwitness.ledger.store import Ledger
from orderwitness.tree import tree_digest
from tests.unit.ledger.helpers import FakeClock
from tests.unit.ledger.test_deliveries import delivery
from tests.unit.ledger.test_fetches import fetch

SHA = "c" * 40
TOP = "project-ccccccc"
STORAGE = "https://codeload.example/owner/project/legacy.tar.gz/" + SHA
ALLOWED = Allowlist.model_validate_json(
    json.dumps({"installations": [{"id": 7, "repository_id": 11, "repository": "owner/project"}]})
)

Entry = tuple[tarfile.TarInfo, bytes | None]


def entry(name: str, kind: bytes = tarfile.REGTYPE, content: bytes = b"", link: str = "") -> Entry:
    info = tarfile.TarInfo(name if name.startswith(("/", "!")) else f"{TOP}/{name}")
    info.name = info.name.removeprefix("!")
    info.type = kind
    info.mode = 0o755 if kind == tarfile.DIRTYPE else 0o644
    info.linkname = link
    if kind == tarfile.REGTYPE:
        info.size = len(content)
        return info, content
    return info, None


def file(name: str, content: bytes = b"x = 1\n") -> Entry:
    return entry(name, content=content)


def directory(name: str) -> Entry:
    return entry(name, tarfile.DIRTYPE)


def symlink(name: str, target: str) -> Entry:
    return entry(name, tarfile.SYMTYPE, link=target)


PROJECT = (
    directory("src"),
    file("src/m.py"),
    directory("tests"),
    file("tests/test_m.py", b"def test_m():\n    pass\n"),
    directory("docs"),
    symlink("docs/m.py", "../src/m.py"),
)


def tarball(*entries: Entry, comment: str | None = SHA, top: bool = True) -> bytes:
    buffer = io.BytesIO()
    headers = {} if comment is None else {"comment": comment}
    with tarfile.open(
        fileobj=buffer, mode="w:gz", format=tarfile.PAX_FORMAT, pax_headers=headers
    ) as made:
        if top:
            made.addfile(directory("!" + TOP)[0])
        for info, content in entries:
            made.addfile(info, None if content is None else io.BytesIO(content))
    return buffer.getvalue()


def leftovers(root: Path) -> list[str]:
    return sorted(path.name for path in root.iterdir()) if root.exists() else []


def test_a_commits_tree_is_kept_read_only_under_its_digest(tmp_path: Path) -> None:
    root = tmp_path / "ledger.db.snapshots"
    tree = unpack(tarball(*PROJECT), SHA, root)
    assert tree.path == root / tree.sha256
    assert (tree.sha256, tree.files) == (tree_digest(tree.path).sha256, 2)
    assert (tree.path / "tests" / "test_m.py").read_bytes() == b"def test_m():\n    pass\n"
    assert (tree.path / "docs" / "m.py").readlink() == Path("../src/m.py")
    assert stat.S_IMODE((tree.path / "src" / "m.py").stat().st_mode) == 0o444
    assert stat.S_IMODE((tree.path / "src").stat().st_mode) == 0o555
    assert stat.S_IMODE(tree.path.stat().st_mode) == 0o555
    assert leftovers(root) == [tree.sha256]
    assert unpack(tarball(*PROJECT), SHA, root) == tree
    assert unpack(tarball(*PROJECT, comment="d" * 40), "d" * 40, root) == tree
    assert leftovers(root) == [tree.sha256]


@pytest.mark.parametrize(
    ("comment", "said"), [("d" * 40, f"commit '{'d' * 40}'"), (None, "no commit")]
)
def test_an_archive_of_another_commit_is_not_kept(
    tmp_path: Path, comment: str | None, said: str
) -> None:
    with pytest.raises(ArchiveError, match=f"the archive names {said}, not {SHA}") as refused:
        unpack(tarball(*PROJECT, comment=comment), SHA, tmp_path)
    assert refused.value.code is SnapshotCode.WRONG_COMMIT
    assert leftovers(tmp_path) == []


@pytest.mark.parametrize(
    ("archive", "reason"),
    [
        (b"not gzip", "not a gzip archive"),
        (gzip.compress(b"not a tar archive" * 100), "not a usable tar archive"),
        (tarball(file("a.py"), file("!other/b.py")), "more than one top-level directory"),
        (tarball(file("!/etc/passwd"), top=False), "is not a plain relative path"),
        (tarball(file("!README"), top=False), "top-level entry is not a directory"),
        (tarball(file("src/../../escape.py")), "is not a plain relative path"),
        (tarball(file("src/./m.py")), "is not a plain relative path"),
        (tarball(file("a\\b.py")), "is not a plain relative path"),
        (tarball(file("a.py"), file("a.py")), "appears twice"),
        (tarball(file("Readme.md"), file("README.md")), "only by case"),
        (tarball(symlink("out", "../../outside")), "points outside the tree"),
        (tarball(symlink("out", "/etc/passwd")), "points outside the tree"),
        (tarball(symlink("sub", "src"), file("sub/x.py")), "is under a symlink"),
        (tarball(symlink("sub", "src"), file("SUB/x.py")), "is under a symlink"),
        (tarball(entry("hard", tarfile.LNKTYPE, link=f"{TOP}/a.py")), "not a file, directory"),
        (tarball(entry("pipe", tarfile.FIFOTYPE)), "not a file, directory"),
        (tarball(entry("dev", tarfile.CHRTYPE)), "not a file, directory"),
        (tarball(file("a/" + "b" * 1100 + ".py")), "a path is over 1024 bytes"),
    ],
)
def test_an_archive_that_could_escape_or_mislead_is_refused_before_anything_is_kept(
    tmp_path: Path, archive: bytes, reason: str
) -> None:
    with pytest.raises(ArchiveError, match=reason) as refused:
        unpack(archive, SHA, tmp_path)
    assert refused.value.code is SnapshotCode.BAD_ARCHIVE
    assert leftovers(tmp_path) == []
    assert not (tmp_path.parent / "escape.py").exists()


def test_an_archive_over_a_bound_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(snapshots, "MAX_UNPACKED_BYTES", 64 * 1024)
    big = tarball(file("big.bin", bytes(64 * 1024)))
    with pytest.raises(ArchiveError, match="decompresses to more than 65536 bytes") as refused:
        unpack(big, SHA, tmp_path)
    assert refused.value.code is SnapshotCode.TOO_LARGE
    monkeypatch.setattr(snapshots, "MAX_MEMBERS", 3)
    with pytest.raises(ArchiveError, match="has over 3 members") as refused:
        unpack(tarball(*PROJECT), SHA, tmp_path)
    assert refused.value.code is SnapshotCode.TOO_LARGE
    assert leftovers(tmp_path) == []


@dataclass
class SourceHost:
    """Answers the App's token and archive requests; ``answers`` overrides either."""

    archive: bytes = field(default_factory=lambda: tarball(*PROJECT))
    answers: dict[str, HttpResponse] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)
    permissions: list[Any] = field(default_factory=list)

    def __call__(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None, limit: int
    ) -> HttpResponse:
        self.asked.append(url)
        routes: dict[str, Callable[[], HttpResponse]] = {
            "token": lambda: HttpResponse(201, {}, json.dumps({"token": "ghs_t"}).encode()),
            "tarball": lambda: HttpResponse(302, {"location": STORAGE}, b""),
            "storage": lambda: HttpResponse(200, {}, self.archive[: limit + 1]),
        }
        if url.endswith("/access_tokens"):
            route = "token"
            self.permissions.append(json.loads(body or b"{}"))
        else:
            route = "storage" if url == STORAGE else "tarball"
        return self.answers.get(route) or routes[route]()


@pytest.fixture(scope="module")
def key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[Ledger]:
    with Ledger.open(tmp_path / "ledger.db", clock=FakeClock()) as opened:
        opened.record_delivery(delivery(sha=SHA))
        opened.record_fetch(fetch())
        yield opened


@dataclass
class Snapshotting:
    ledger: Ledger
    root: Path
    host: SourceHost
    key: rsa.RSAPrivateKey

    @property
    def app(self) -> GitHubApp:
        return GitHubApp("Iv23li", self.key, transport=self.host, api=API, clock=lambda: 1e9)

    def __call__(self, allowlist: Allowlist = ALLOWED) -> Any:
        (waiting,) = self.ledger.unsnapshotted() or self.ledger.deliveries()
        return snapshot_commit(
            self.ledger, waiting, app=self.app, allowlist=allowlist, root=self.root
        )


@pytest.fixture
def take(ledger: Ledger, tmp_path: Path, key: rsa.RSAPrivateKey) -> Snapshotting:
    return Snapshotting(ledger, snapshot_root(tmp_path / "ledger.db"), SourceHost(), key)


def test_a_captured_commit_is_snapshotted_once_with_a_contents_token(take: Snapshotting) -> None:
    got = take()
    assert (got.code, got.reason, got.files) == (SnapshotCode.SNAPSHOTTED, "2 files", 2)
    assert got.tree_sha256 == tree_digest(take.root / got.tree_sha256).sha256
    assert take.host.permissions == [{"permissions": {"contents": "read"}, "repository_ids": [11]}]
    assert take.host.asked[1:] == [f"{API}/repos/owner/project/tarball/{SHA}", STORAGE]
    assert take.ledger.unsnapshotted() == ()
    asked = len(take.host.asked)
    assert take() == got
    assert len(take.host.asked) == asked


def test_a_refusal_is_recorded_and_tried_again(take: Snapshotting) -> None:
    take.host.answers["tarball"] = HttpResponse(403, {}, b"{}")
    refused = take()
    assert (refused.code, refused.status) == (SnapshotCode.REFUSED, 403)
    assert refused.reason == "GitHub answered 403 to the source archive"
    del take.host.answers["tarball"]
    assert take().code is SnapshotCode.SNAPSHOTTED
    assert [s.code for s in take.ledger.snapshots()] == [
        SnapshotCode.REFUSED,
        SnapshotCode.SNAPSHOTTED,
    ]


def test_an_archive_judged_once_stays_judged(take: Snapshotting) -> None:
    take.host.archive = tarball(*PROJECT, comment="d" * 40)
    judged = take()
    assert judged.code is SnapshotCode.WRONG_COMMIT
    take.host.archive = tarball(*PROJECT)
    asked = len(take.host.asked)
    assert take() == judged
    assert len(take.host.asked) == asked
    assert leftovers(take.root) == []


def test_a_download_over_the_bound_is_refused(
    take: Snapshotting, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(snapshots, "MAX_TARBALL_BYTES", 100)
    got = take()
    assert (got.code, got.reason) == (SnapshotCode.TOO_LARGE, "the archive is over 100 bytes")


def test_an_outage_records_nothing(take: Snapshotting) -> None:
    take.host.answers["storage"] = HttpResponse(503, {}, b"")
    with pytest.raises(GitHubUnavailableError):
        take()
    assert take.ledger.snapshots() == ()
    assert leftovers(take.root) == []


def test_a_commit_the_allowlist_no_longer_covers_is_skipped(take: Snapshotting) -> None:
    other = Allowlist.model_validate_json(
        json.dumps({"installations": [{"id": 7, "repository_id": 12, "repository": "owner/other"}]})
    )
    with pytest.raises(SkippedError, match="no longer reports on repository 11"):
        take(other)
    assert take.host.asked == []
    assert take.ledger.snapshots() == ()


def remove_tree(path: Path) -> None:
    snapshots._remove(path)


def test_a_missing_tree_is_fetched_again_and_must_match(take: Snapshotting) -> None:
    got = take()
    kept = take.root / str(got.tree_sha256)
    remove_tree(kept)
    tree = restore_tree(got, app=take.app, allowlist=ALLOWED, root=take.root)
    assert tree.path == kept
    assert tree_digest(kept).sha256 == got.tree_sha256
    assert take.ledger.snapshots() == (got,)
    remove_tree(kept)
    take.host.archive = tarball(*PROJECT, file("new.py"))
    with pytest.raises(ArchiveError, match=r"now gives tree .*, not the recorded"):
        restore_tree(got, app=take.app, allowlist=ALLOWED, root=take.root)
    assert leftovers(take.root) == []
