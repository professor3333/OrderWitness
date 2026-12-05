"""A content digest of a project's source tree.

The digest is byte-for-byte the one this shell pipeline prints, which is what
the recipes record, so a tree can be checked with either tool::

    find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256

Only regular files count; symlinks are skipped, as ``find -type f`` skips them.
"""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path

_CHUNK = 1 << 20


@dataclass(frozen=True)
class TreeDigest:
    sha256: str
    files: int


def tree_digest(root: Path) -> TreeDigest:
    """Digest every regular file under ``root``, ordered by path bytes."""
    root = root.resolve(strict=True)
    entries: list[tuple[bytes, Path]] = []
    for directory, _subdirectories, names in os.walk(root, followlinks=False):
        for name in names:
            path = Path(directory, name)
            if not stat.S_ISREG(path.lstat().st_mode):
                continue
            relative = "./" + path.relative_to(root).as_posix()
            if "\n" in relative or "\\" in relative:
                raise ValueError(f"file name cannot be digested unambiguously: {relative!r}")
            entries.append((os.fsencode(relative), path))
    entries.sort(key=lambda entry: entry[0])
    outer = hashlib.sha256()
    for encoded, path in entries:
        outer.update(_file_sha256(path).encode() + b"  " + encoded + b"\n")
    return TreeDigest(sha256=outer.hexdigest(), files=len(entries))


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()
