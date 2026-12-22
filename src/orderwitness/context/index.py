"""An index of a project's Python definitions, for the ``locate`` and ``read`` tools (ADR 0029).

Source is data: every file is parsed with ``ast`` and never imported or run. Files are found
the way the tree digest finds them, so a link is never followed and nothing indexed lies
outside the tree. Each class, function and method becomes one entry with the literal facts
the static reading finds in it. The index holds no source text; ``read`` takes lines from the
file itself, after checking that it is still the blob the index saw.
"""

from __future__ import annotations

import ast
import hashlib
import itertools
import os
import platform
import re
import stat
import warnings
from collections.abc import Iterable, Iterator
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal

from pydantic import Field

from orderwitness.context.writes import (
    MAX_SOURCE_BYTES,
    SETUP_NAMES,
    ModuleReading,
    WriteKind,
)
from orderwitness.models.base import StrictModel
from orderwitness.tree import tree_digest

INDEX_VERSION: Literal[1] = 1

SKIPPED_DIRECTORIES = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".tox",
        ".nox",
        ".venv",
        "venv",
        ".eggs",
        "build",
        "dist",
        "__pycache__",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        "site-packages",
        "node_modules",
    }
)
"""Version control, environments, build output, caches and vendored packages."""

_TEST_FILE = re.compile(r"(test_.*|.*_test|tests?)\.py")
_FIXTURE_DECORATORS = frozenset({"fixture", "yield_fixture"})

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class DefinitionKind(StrEnum):
    TEST = "test"
    FIXTURE = "fixture"
    SETUP = "setup"
    CLASS = "class"
    FUNCTION = "function"


class Definition(StrictModel):
    """One class, function or method, and the literal facts the static reading found in it."""

    path: str
    blob: Sha256
    qualname: str
    kind: DefinitionKind
    start_line: int = Field(ge=1)
    """The first decorator's line, or the definition's own."""
    end_line: int = Field(ge=1)
    env_writes: tuple[str, ...] = ()
    env_reads: tuple[str, ...] = ()
    attribute_writes: tuple[str, ...] = ()
    """``name.attr`` targets of imported names and module globals that the definition assigns."""
    names: tuple[str, ...] = ()
    """Identifier-like string literals it mentions, such as a key it passes to a helper."""

    @property
    def test_id(self) -> str:
        """The node ID pytest gives the test this definition is, without parameters."""
        return "::".join((self.path, *self.qualname.split(".")))


class IndexedFile(StrictModel):
    path: str
    blob: Sha256
    note: str | None = None
    """Why the file has no entries: it does not parse, is too large, or looks like a secret."""


class CodeIndex(StrictModel):
    version: Literal[1] = INDEX_VERSION
    tree: Sha256
    """The tree digest the index was built from."""
    parser: str
    """The Python version whose ``ast`` parsed the files."""
    files: tuple[IndexedFile, ...]
    definitions: tuple[Definition, ...]

    @property
    def unsupported(self) -> tuple[IndexedFile, ...]:
        return tuple(file for file in self.files if file.note is not None)


def build_index(root: Path) -> CodeIndex:
    """Index every Python file in the tree under ``root``, in path order."""
    root = root.resolve(strict=True)
    files: list[IndexedFile] = []
    definitions: list[Definition] = []
    for relative, path in python_files(root):
        data = path.read_bytes()
        blob = hashlib.sha256(data).hexdigest()
        note = _refusal(relative, len(data))
        tree: ast.Module | None = None
        if note is None:
            try:
                with warnings.catch_warnings():
                    # Old projects' invalid escapes are not this tool's to report.
                    warnings.simplefilter("ignore", SyntaxWarning)
                    tree = ast.parse(data, filename=relative)
            except (SyntaxError, ValueError):
                note = "does not parse under this Python"
        files.append(IndexedFile(path=relative, blob=blob, note=note))
        if tree is not None:
            definitions.extend(_definitions(tree, relative, blob))
    return CodeIndex(
        tree=tree_digest(root).sha256,
        parser=platform.python_version(),
        files=tuple(files),
        definitions=tuple(definitions),
    )


def python_files(root: Path) -> Iterator[tuple[str, Path]]:
    """Regular ``.py`` files under ``root`` outside skipped directories, ordered by path."""
    found: list[tuple[str, Path]] = []
    for directory, subdirectories, names in os.walk(root, followlinks=False):
        subdirectories[:] = [name for name in subdirectories if not skipped_directory(name)]
        for name in names:
            path = Path(directory, name)
            if name.endswith(".py") and stat.S_ISREG(path.lstat().st_mode):
                found.append((path.relative_to(root).as_posix(), path))
    yield from sorted(found)


def skipped_directory(name: str) -> bool:
    return name in SKIPPED_DIRECTORIES or name.endswith(".egg-info")


_SECRET_WORDS = frozenset(
    {"secret", "secrets", "credential", "credentials", "password", "passwords", "passwd"}
    | {"apikey", "privatekey", "accesskey"}
)
_SECRET_PAIRS = frozenset(
    {("private", "key"), ("api", "key"), ("access", "key"), ("access", "token"), ("auth", "token")}
)
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")


def secret_looking(relative: str) -> bool:
    """Whether a part of the path names a store of secrets, word by word.

    ``secrets.py``, ``db_password.py`` and ``privateKey.py`` are; ``auth.py``, ``session.py``
    and ``tokens.py`` are code. The handle policy's hints match any part of a name, which is
    right for an environment key that is then never tested, but here would hide whole packages.
    """
    for part in relative.split("/"):
        words = [word.lower() for word in _WORD.findall(part.removesuffix(".py"))]
        if _SECRET_WORDS.intersection(words) or _SECRET_PAIRS.intersection(
            itertools.pairwise(words)
        ):
            return True
    return False


class SourceRefusedError(Exception):
    """A span whose file may not be shown, or is no longer the blob the index saw."""

    def __init__(self, code: Literal["STALE", "DENIED"], message: str) -> None:
        super().__init__(message)
        self.code = code


def checked_source(root: Path, path: str, blob: str) -> bytes:
    """The bytes of ``path`` under ``root``, if they may be shown and are still ``blob``.

    A path outside the tree, through a link, in a skipped directory or named like a secret is
    ``DENIED``; a file that is gone or changed is ``STALE``.
    """
    relative = PurePosixPath(path)
    parts = relative.parts
    if relative.is_absolute() or not parts or any(part in ("..", ".") for part in parts):
        raise SourceRefusedError("DENIED", f"{path} is not a path inside the tree")
    if any(skipped_directory(part) for part in parts[:-1]) or not path.endswith(".py"):
        raise SourceRefusedError("DENIED", f"{path} is not an indexed source file")
    if secret_looking(path):
        raise SourceRefusedError("DENIED", f"{path} is named like a secret")
    current = root
    mode = 0
    for part in parts:
        current = current / part
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            raise SourceRefusedError("STALE", f"{path} is no longer in the tree") from None
        if stat.S_ISLNK(mode):
            raise SourceRefusedError("DENIED", f"{path} goes through a link")
    if not stat.S_ISREG(mode):
        raise SourceRefusedError("DENIED", f"{path} is not a regular file")
    data = current.read_bytes()
    if hashlib.sha256(data).hexdigest() != blob:
        raise SourceRefusedError("STALE", f"{path} has changed since it was indexed")
    return data


def _refusal(relative: str, size: int) -> str | None:
    if secret_looking(relative):
        return "its path looks like a secret"
    if size > MAX_SOURCE_BYTES:
        return "too large to read"
    return None


def _definitions(tree: ast.Module, path: str, blob: str) -> Iterator[Definition]:
    reading = ModuleReading(tree)
    name = path.rsplit("/", 1)[-1]
    is_test_file = _TEST_FILE.fullmatch(name) is not None or name == "conftest.py"
    yield from _walk(tree.body, (), reading, path, blob, is_test_file, in_class=False)


def _walk(
    body: list[ast.stmt],
    outer: tuple[str, ...],
    reading: ModuleReading,
    path: str,
    blob: str,
    is_test_file: bool,
    *,
    in_class: bool,
) -> Iterator[Definition]:
    for node in _definition_nodes(body):
        qualname = (*outer, node.name)
        start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        end = node.end_lineno or node.lineno
        if isinstance(node, ast.ClassDef):
            yield Definition(
                path=path,
                blob=blob,
                qualname=".".join(qualname),
                kind=DefinitionKind.CLASS,
                start_line=start,
                end_line=end,
            )
            yield from _walk(node.body, qualname, reading, path, blob, is_test_file, in_class=True)
            continue
        writes = reading.writes(node)
        yield Definition(
            path=path,
            blob=blob,
            qualname=".".join(qualname),
            kind=_kind(node, is_test_file, in_class=in_class, nested=len(outer) > 0),
            start_line=start,
            end_line=end,
            env_writes=_unique(w.target for w in writes if w.kind is WriteKind.ENV_KEY),
            env_reads=_unique(read.key for read in reading.env_reads(node)),
            attribute_writes=_unique(
                w.target
                for w in writes
                if w.kind in (WriteKind.IMPORTED_ATTRIBUTE, WriteKind.MODULE_GLOBAL)
            ),
            names=reading.names(node),
        )
        yield from _walk(node.body, qualname, reading, path, blob, is_test_file, in_class=False)


def _definition_nodes(
    body: list[ast.stmt],
) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]:
    """Definitions in a block, including those under ``if``, ``try`` and ``with``."""
    for statement in body:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            yield statement
        elif isinstance(statement, ast.If | ast.Try | ast.With | ast.AsyncWith):
            for name in ("body", "orelse", "finalbody"):
                yield from _definition_nodes(getattr(statement, name, []) or [])
            for handler in getattr(statement, "handlers", []) or []:
                yield from _definition_nodes(handler.body)


def _kind(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    is_test_file: bool,
    *,
    in_class: bool,
    nested: bool,
) -> DefinitionKind:
    if any(_is_fixture(decorator) for decorator in node.decorator_list):
        return DefinitionKind.FIXTURE
    if not is_test_file or (nested and not in_class):
        return DefinitionKind.FUNCTION
    if node.name in SETUP_NAMES:
        return DefinitionKind.SETUP
    if node.name.startswith("test"):
        return DefinitionKind.TEST
    return DefinitionKind.FUNCTION


def _is_fixture(decorator: ast.expr) -> bool:
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    if isinstance(target, ast.Name):
        return target.id in _FIXTURE_DECORATORS
    return isinstance(target, ast.Attribute) and target.attr in _FIXTURE_DECORATORS


def _unique(values: Iterable[str | None]) -> tuple[str, ...]:
    """The values in first-seen order, once each."""
    return tuple(dict.fromkeys(value for value in values if value is not None))
