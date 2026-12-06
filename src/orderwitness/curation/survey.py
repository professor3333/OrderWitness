"""Survey a fetched project's source tree for the facts a guest recipe needs.

Everything is read as data: ``setup.py`` is parsed with ``ast``, never run, and
configuration files are read as text. The survey only gathers hints; choosing
an interpreter and dependencies stays a curator's recorded decision.
"""

from __future__ import annotations

import ast
import configparser
import re
import tomllib
from collections.abc import Iterable
from pathlib import Path

from orderwitness.models.base import StrictModel

_VERSION = re.compile(r"\b(?:py|python)?([23])\.?(\d{1,2})\b")
_CLASSIFIER = re.compile(r"Programming Language :: Python :: ([23]\.\d{1,2})$")
_TOX_ENV = re.compile(r"\bpy([23])(\d{1,2})\b")
_PIN = re.compile(r"^\s*pytest\s*([=<>~!][^;#\s]*)", re.MULTILINE)
_SKIP_DIRS = frozenset({".git", ".tox", ".venv", "venv", "node_modules", "build", "dist"})
MAX_PY_FILES = 5000


class Survey(StrictModel):
    python_requires: tuple[str, ...] = ()
    classifier_versions: tuple[str, ...] = ()
    tox_versions: tuple[str, ...] = ()
    ci_versions: tuple[str, ...] = ()
    install_requires: tuple[str, ...] = ()
    test_requires: tuple[str, ...] = ()
    requirement_files: tuple[str, ...] = ()
    pytest_config: tuple[str, ...] = ()
    pytest_pins: tuple[str, ...] = ()
    src_layout: bool = False
    python_files: int = 0
    unparseable_files: tuple[str, ...] = ()
    """Files that do not parse as current Python 3, often Python 2 only."""


def survey(root: Path) -> Survey:
    root = root.resolve(strict=True)
    setup_py = _setup_py(root / "setup.py")
    setup_cfg = _setup_cfg(root / "setup.cfg")
    pyproject = _pyproject(root / "pyproject.toml")
    requirement_files = sorted(
        str(p.relative_to(root))
        for pattern in ("requirements*.txt", "requirements/*.txt", "*requirements*.in")
        for p in root.glob(pattern)
        if p.is_file() and not p.is_symlink()
    )
    pins = sorted(
        {
            f"{name}: pytest{match}"
            for name in requirement_files
            for match in _PIN.findall(_text(root / name))
        }
    )
    py_files, unparseable = _python_files(root)
    return Survey(
        python_requires=_unique(
            setup_py.get("python_requires", [])
            + setup_cfg.get("python_requires", [])
            + pyproject.get("python_requires", [])
        ),
        classifier_versions=_unique(
            match.group(1)
            for c in setup_py.get("classifiers", [])
            + setup_cfg.get("classifiers", [])
            + pyproject.get("classifiers", [])
            if (match := _CLASSIFIER.match(c.strip()))
        ),
        tox_versions=_tox_versions(root / "tox.ini"),
        ci_versions=_ci_versions(root),
        install_requires=_unique(
            setup_py.get("install_requires", [])
            + setup_cfg.get("install_requires", [])
            + pyproject.get("install_requires", [])
        ),
        test_requires=_unique(
            setup_py.get("test_requires", []) + setup_cfg.get("test_requires", [])
        ),
        requirement_files=tuple(requirement_files),
        pytest_config=_pytest_config(root),
        pytest_pins=tuple(pins),
        src_layout=(root / "src").is_dir()
        and any(p.is_dir() for p in (root / "src").iterdir() if not p.name.startswith(".")),
        python_files=py_files,
        unparseable_files=tuple(unparseable[:20]),
    )


def _unique(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def _text(path: Path) -> str:
    try:
        if path.is_symlink() or not path.is_file():
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _setup_py(path: Path) -> dict[str, list[str]]:
    """Literal keyword arguments of the ``setup()`` call."""
    try:
        tree = ast.parse(_text(path))
    except SyntaxError:
        return {}
    found: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _called(node) in {"setup", "setuptools.setup"}):
            continue
        for keyword in node.keywords:
            value = _literal(keyword.value)
            if keyword.arg in {"python_requires", "install_requires", "classifiers"}:
                found[keyword.arg] = _strings(value)
            elif keyword.arg == "tests_require":
                found.setdefault("test_requires", []).extend(_strings(value))
            elif keyword.arg == "extras_require" and isinstance(value, dict):
                for extra, requirements in value.items():
                    if isinstance(extra, str) and re.search(r"test|dev", extra):
                        found.setdefault("test_requires", []).extend(_strings(requirements))
    return found


def _called(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return f"{func.value.id}.{func.attr}"
    return ""


def _literal(node: ast.expr) -> object:
    try:
        return ast.literal_eval(node)
    except (ValueError, SyntaxError, TypeError, RecursionError):
        return None


def _strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list | tuple):
        return [v for v in value if isinstance(v, str)]
    return []


def _setup_cfg(path: Path) -> dict[str, list[str]]:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(_text(path))
    except configparser.Error:
        return {}
    found: dict[str, list[str]] = {}

    def lines(section: str, option: str) -> list[str]:
        raw = parser.get(section, option, fallback="")
        return [line.strip() for line in raw.splitlines() if line.strip()]

    found["python_requires"] = lines("options", "python_requires")
    found["install_requires"] = lines("options", "install_requires")
    found["classifiers"] = lines("metadata", "classifiers")
    tests: list[str] = []
    if parser.has_section("options.extras_require"):
        for extra in parser.options("options.extras_require"):
            if re.search(r"test|dev", extra):
                tests += lines("options.extras_require", extra)
    found["test_requires"] = tests
    return found


def _pyproject(path: Path) -> dict[str, list[str]]:
    try:
        data = tomllib.loads(_text(path))
    except tomllib.TOMLDecodeError:
        return {}
    project = data.get("project", {})
    poetry = data.get("tool", {}).get("poetry", {})
    poetry_python = poetry.get("dependencies", {}).get("python")
    return {
        "python_requires": _strings(project.get("requires-python")) + _strings(poetry_python),
        "install_requires": _strings(project.get("dependencies")),
        "classifiers": _strings(project.get("classifiers")) + _strings(poetry.get("classifiers")),
    }


def _tox_versions(path: Path) -> tuple[str, ...]:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(_text(path))
    except configparser.Error:
        return ()
    envlist = parser.get("tox", "envlist", fallback="")
    return _unique(f"{major}.{minor}" for major, minor in _TOX_ENV.findall(envlist))


def _ci_versions(root: Path) -> tuple[str, ...]:
    """Python versions named in Travis or GitHub Actions configuration."""
    texts = [_text(root / ".travis.yml")]
    workflows = root / ".github" / "workflows"
    if workflows.is_dir():
        texts += [_text(p) for p in sorted(workflows.glob("*.y*ml"))]
    versions: list[str] = []
    for text in texts:
        for line in text.splitlines():
            if re.search(r"python(-version)?\s*:|^\s*-\s*['\"]?[23]\.\d", line):
                versions += [f"{m}.{n}" for m, n in _VERSION.findall(line)]
    return _unique(sorted(set(versions), key=lambda v: tuple(int(p) for p in v.split("."))))


def _pytest_config(root: Path) -> tuple[str, ...]:
    found = []
    if (root / "pytest.ini").is_file():
        found.append("pytest.ini")
    for name, marker in (
        ("tox.ini", "[pytest]"),
        ("setup.cfg", "[tool:pytest]"),
        ("pyproject.toml", "[tool.pytest.ini_options]"),
    ):
        if marker in _text(root / name):
            found.append(name)
    if any(True for _ in _limited_glob(root, "conftest.py")):
        found.append("conftest.py")
    return tuple(found)


def _limited_glob(root: Path, name: str) -> list[Path]:
    return [p for p in _walk_py(root) if p.name == name]


def _walk_py(root: Path) -> list[Path]:
    files: list[Path] = []
    stack = [root]
    while stack and len(files) < MAX_PY_FILES:
        directory = stack.pop()
        for entry in sorted(directory.iterdir()):
            if entry.is_symlink():
                continue
            if entry.is_dir() and entry.name not in _SKIP_DIRS:
                stack.append(entry)
            elif entry.suffix == ".py" and entry.is_file():
                files.append(entry)
    return files


def _python_files(root: Path) -> tuple[int, list[str]]:
    files = _walk_py(root)
    unparseable = []
    for path in files:
        try:
            ast.parse(path.read_bytes(), filename=str(path))
        except (SyntaxError, ValueError):
            unparseable.append(str(path.relative_to(root)))
    return len(files), sorted(unparseable)
