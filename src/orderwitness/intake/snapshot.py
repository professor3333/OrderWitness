"""Snapshots of a captured delivery's commit (ADR 0036).

The commit's source archive is downloaded as the App, with a token that can read the one
repository's contents, checked to be that commit, decompressed and checked within bounds, and
unpacked read-only beside the ledger under its tree digest. Nothing is written into the tree
until every member has been checked, and the checks do not rely on the ``data`` extraction
filter alone, which some Python 3.12 releases let symlinks get past.
"""

from __future__ import annotations

import gzip
import io
import os
import posixpath
import shutil
import stat
import tarfile
import tempfile
import unicodedata
import zlib
from dataclasses import dataclass
from pathlib import Path

from orderwitness.intake.fetch import SkippedError
from orderwitness.intake.github import GitHubApp, GitHubRefusedError, Scope
from orderwitness.intake.webhook import Allowlist
from orderwitness.ledger.records import (
    DELIVERY_REASON_MAX,
    Delivery,
    Snapshot,
    SnapshotCode,
)
from orderwitness.ledger.store import Ledger
from orderwitness.tree import tree_digest

MAX_TARBALL_BYTES = 64 * 2**20
"""The most a commit's archive may take to download."""
MAX_UNPACKED_BYTES = 256 * 2**20
"""The most the archive may decompress to, which bounds its files' sizes too."""
MAX_MEMBERS = 20_000
MAX_NAME_BYTES = 1024
"""The longest path a member, or a symlink's target, may name inside the tree."""
_CHUNK = 1 << 20
_READ_ONLY_FILE = 0o444
_READ_ONLY_DIRECTORY = 0o555


def snapshot_root(ledger: Path) -> Path:
    """Where a ledger's snapshots are kept: ``LEDGER.snapshots/<tree digest>/``."""
    return Path(f"{ledger}.snapshots")


def missing_trees(ledger: Ledger, root: Path) -> tuple[Snapshot, ...]:
    """Each commit's latest snapshot that holds a tree no longer in the store under ``root``."""
    latest = {(s.repository_id, s.sha): s for s in ledger.snapshots()}
    return tuple(
        s
        for s in latest.values()
        if s.tree_sha256 is not None and not (root / s.tree_sha256).is_dir()
    )


class ArchiveError(Exception):
    """The archive is not one this commit's snapshot may be made from."""

    def __init__(self, code: SnapshotCode, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.reason = reason


@dataclass(frozen=True)
class Tree:
    sha256: str
    files: int
    path: Path


def unpack(archive: bytes, sha: str, root: Path) -> Tree:
    """Check one commit's gzipped tar archive and keep its tree read-only under its digest.

    Raises ``ArchiveError`` with the snapshot code when the archive is not that commit's, is
    over a bound, or holds a member that could escape the tree. A tree already kept under the
    same digest is reused.
    """
    root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".partial-", dir=root))
    try:
        plain = staging / "archive.tar"
        _decompress(archive, plain)
        tree = staging / "tree"
        tree.mkdir()
        _extract(plain, sha, tree)
        digest = tree_digest(tree)
        kept = root / digest.sha256
        if kept.is_dir():
            if tree_digest(kept) != digest:
                raise ArchiveError(
                    SnapshotCode.BAD_ARCHIVE, f"a different tree is kept under {digest.sha256}"
                )
        else:
            _make_read_only(tree)
            _move(tree, kept)
        return Tree(digest.sha256, digest.files, kept)
    finally:
        _remove(staging)


def snapshot_commit(
    ledger: Ledger, delivery: Delivery, *, app: GitHubApp, allowlist: Allowlist, root: Path
) -> Snapshot:
    """Snapshot the source of a captured delivery's commit and record the attempt.

    A refusal is recorded with GitHub's status, and an archive that is not the commit's or is
    over a bound with its reason. GitHub being unreachable raises ``GitHubUnavailableError``
    and records nothing. A commit already settled gets its recorded attempt back.
    """
    if delivery.repository_id is None or delivery.sha is None:
        raise ValueError(f"delivery {delivery.delivery_id} names no commit")
    commit = _Commit(delivery.installation, delivery.repository_id, delivery.sha)
    latest = ledger.snapshot(delivery.repository_id, delivery.sha)
    if latest is not None and latest.code is not SnapshotCode.REFUSED:
        return latest
    approved = allowlist.approved(delivery.installation)
    if approved is None or approved.repository_id != delivery.repository_id:
        raise SkippedError(
            f"installation {delivery.installation} no longer reports on repository"
            f" {delivery.repository_id}; change the allowlist to snapshot it"
        )
    try:
        token = app.installation_token(
            delivery.installation, approved.repository_id, Scope.CONTENTS_READ
        )
        archive = app.tarball(token, approved.repository, delivery.sha, MAX_TARBALL_BYTES)
        if len(archive) > MAX_TARBALL_BYTES:
            raise ArchiveError(
                SnapshotCode.TOO_LARGE, f"the archive is over {MAX_TARBALL_BYTES} bytes"
            )
        tree = unpack(archive, delivery.sha, root)
    except GitHubRefusedError as error:
        return _record(ledger, commit, SnapshotCode.REFUSED, str(error), status=error.status)
    except ArchiveError as error:
        return _record(ledger, commit, error.code, error.reason)
    noun = "file" if tree.files == 1 else "files"
    return _record(
        ledger,
        commit,
        SnapshotCode.SNAPSHOTTED,
        f"{tree.files} {noun}",
        tree_sha256=tree.sha256,
        files=tree.files,
    )


def restore_tree(snapshot: Snapshot, *, app: GitHubApp, allowlist: Allowlist, root: Path) -> Tree:
    """Download a recorded snapshot's tree again when it is missing; it must match the record.

    Nothing is recorded. Raises ``ArchiveError`` if the archive now gives another tree, which
    is then discarded, and ``SkippedError`` if the allowlist no longer covers the repository.
    """
    if snapshot.code is not SnapshotCode.SNAPSHOTTED or snapshot.tree_sha256 is None:
        raise ValueError(f"commit {snapshot.sha[:12]} has no snapshot to restore")
    kept = root / snapshot.tree_sha256
    if kept.is_dir():
        return Tree(snapshot.tree_sha256, snapshot.files or 0, kept)
    approved = allowlist.approved(snapshot.installation)
    if approved is None or approved.repository_id != snapshot.repository_id:
        raise SkippedError(
            f"installation {snapshot.installation} no longer reports on repository"
            f" {snapshot.repository_id}; change the allowlist to restore its snapshot"
        )
    token = app.installation_token(
        snapshot.installation, approved.repository_id, Scope.CONTENTS_READ
    )
    archive = app.tarball(token, approved.repository, snapshot.sha, MAX_TARBALL_BYTES)
    if len(archive) > MAX_TARBALL_BYTES:
        raise ArchiveError(SnapshotCode.TOO_LARGE, f"the archive is over {MAX_TARBALL_BYTES} bytes")
    root.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix=".restoring-", dir=root))
    try:
        tree = unpack(archive, snapshot.sha, scratch)
        if tree.sha256 != snapshot.tree_sha256:
            raise ArchiveError(
                SnapshotCode.BAD_ARCHIVE,
                f"the archive now gives tree {tree.sha256[:16]}, not the recorded"
                f" {snapshot.tree_sha256[:16]}",
            )
        _move(tree.path, kept)
    finally:
        _remove(scratch)
    return Tree(tree.sha256, tree.files, kept)


def _decompress(archive: bytes, into: Path) -> None:
    total = 0
    with gzip.GzipFile(fileobj=io.BytesIO(archive)) as unzipped, into.open("wb") as out:
        while True:
            try:
                chunk = unzipped.read(_CHUNK)
            except (OSError, EOFError, zlib.error) as error:
                raise ArchiveError(
                    SnapshotCode.BAD_ARCHIVE, f"not a gzip archive: {error}"
                ) from error
            if not chunk:
                return
            total += len(chunk)
            if total > MAX_UNPACKED_BYTES:
                raise ArchiveError(
                    SnapshotCode.TOO_LARGE,
                    f"the archive decompresses to more than {MAX_UNPACKED_BYTES} bytes",
                )
            out.write(chunk)


def _extract(plain: Path, sha: str, tree: Path) -> None:
    try:
        with tarfile.open(plain, "r:") as tar:
            named = tar.pax_headers.get("comment")
            if named != sha:
                said = "no commit" if named is None else f"commit {named[:40]!r}"
                raise ArchiveError(
                    SnapshotCode.WRONG_COMMIT, f"the archive names {said}, not {sha}"
                )
            members = _checked(tar)
            tar.extractall(tree, members=members, filter="data")
    except tarfile.TarError as error:
        raise ArchiveError(
            SnapshotCode.BAD_ARCHIVE, f"not a usable tar archive: {error}"
        ) from error


def _checked(tar: tarfile.TarFile) -> list[tarfile.TarInfo]:
    """Every member, renamed without the top-level directory, once each has been checked."""
    top: str | None = None
    members: list[tarfile.TarInfo] = []
    seen: set[str] = set()
    links: set[str] = set()
    for count, member in enumerate(tar, start=1):
        if count > MAX_MEMBERS:
            raise ArchiveError(
                SnapshotCode.TOO_LARGE, f"the archive has over {MAX_MEMBERS} members"
            )
        first, _, inside = member.name.partition("/")
        if top is None:
            _check_name(first)
            top = first
        elif first != top:
            raise ArchiveError(
                SnapshotCode.BAD_ARCHIVE, "the archive has more than one top-level directory"
            )
        inside = inside.rstrip("/")
        if not inside:
            if not member.isdir():
                raise ArchiveError(
                    SnapshotCode.BAD_ARCHIVE, "the top-level entry is not a directory"
                )
            continue
        _check_name(inside)
        folded = _folded(inside)
        if folded in seen:
            raise ArchiveError(
                SnapshotCode.BAD_ARCHIVE,
                f"{inside!r} appears twice, or differs from another path only by case",
            )
        parents = folded.split("/")[:-1]
        if any("/".join(parents[: i + 1]) in links for i in range(len(parents))):
            raise ArchiveError(SnapshotCode.BAD_ARCHIVE, f"{inside!r} is under a symlink")
        if member.issym():
            _check_link(inside, member.linkname)
            links.add(folded)
        elif member.issparse() or not (member.isreg() or member.isdir()):
            raise ArchiveError(
                SnapshotCode.BAD_ARCHIVE, f"{inside!r} is not a file, directory or symlink"
            )
        seen.add(folded)
        member.name = inside
        members.append(member)
    if top is None:
        raise ArchiveError(SnapshotCode.BAD_ARCHIVE, "the archive is empty")
    return members


def _folded(name: str) -> str:
    """The name as a case- and normalization-insensitive file system sees it, like macOS's."""
    return unicodedata.normalize("NFC", name).casefold()


def _check_name(name: str) -> None:
    if len(name.encode()) > MAX_NAME_BYTES:
        raise ArchiveError(SnapshotCode.BAD_ARCHIVE, f"a path is over {MAX_NAME_BYTES} bytes")
    parts = name.split("/")
    if any(part in ("", ".", "..") for part in parts) or "\\" in name or "\n" in name:
        raise ArchiveError(SnapshotCode.BAD_ARCHIVE, f"{name!r} is not a plain relative path")


def _check_link(name: str, target: str) -> None:
    if len(target.encode()) > MAX_NAME_BYTES or not target or target.startswith("/"):
        raise ArchiveError(
            SnapshotCode.BAD_ARCHIVE, f"the symlink {name!r} points outside the tree"
        )
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
    if resolved == ".." or resolved.startswith("../"):
        raise ArchiveError(
            SnapshotCode.BAD_ARCHIVE, f"the symlink {name!r} points outside the tree"
        )


def _make_read_only(tree: Path) -> None:
    for directory, subdirectories, names in os.walk(tree, topdown=False):
        for name in names:
            path = Path(directory, name)
            if not path.is_symlink():
                path.chmod(_READ_ONLY_FILE)
        for name in subdirectories:
            path = Path(directory, name)
            if not path.is_symlink():
                path.chmod(_READ_ONLY_DIRECTORY)
    tree.chmod(_READ_ONLY_DIRECTORY)


def _move(tree: Path, kept: Path) -> None:
    """Move a read-only tree to where it is kept; moving a directory needs it writable."""
    tree.chmod(_READ_ONLY_DIRECTORY | stat.S_IWUSR)
    tree.rename(kept)
    kept.chmod(_READ_ONLY_DIRECTORY)
    _sync_directory(kept.parent)


def _make_writable(path: Path) -> None:
    for directory, subdirectories, _names in os.walk(path):
        for name in subdirectories:
            child = Path(directory, name)
            if not child.is_symlink():
                child.chmod(child.stat().st_mode | stat.S_IWUSR)
    if path.exists():
        path.chmod(path.stat().st_mode | stat.S_IWUSR)


def _remove(path: Path) -> None:
    _make_writable(path)
    shutil.rmtree(path, ignore_errors=True)


def _sync_directory(path: Path) -> None:
    handle = os.open(path, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


@dataclass(frozen=True)
class _Commit:
    installation: int
    repository_id: int
    sha: str


def _record(
    ledger: Ledger,
    commit: _Commit,
    code: SnapshotCode,
    reason: str,
    *,
    status: int | None = None,
    tree_sha256: str | None = None,
    files: int | None = None,
) -> Snapshot:
    if len(reason) > DELIVERY_REASON_MAX:
        reason = reason[: DELIVERY_REASON_MAX - 1] + "…"
    return ledger.record_snapshot(
        Snapshot(
            sequence=1,
            repository_id=commit.repository_id,
            sha=commit.sha,
            installation=commit.installation,
            attempted_ms=0,
            code=code,
            reason=reason,
            status=status,
            tree_sha256=tree_sha256,
            files=files,
        )
    )
