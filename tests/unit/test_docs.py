"""The committed Markdown stays navigable: its links resolve and the tests it cites exist."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
from collections import Counter
from functools import cache
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

LINK = re.compile(r"\]\(([^)\s]+)\)")
HTML_LINK = re.compile(r'\b(?:href|src|srcset)="([^"\s]+)"')
"""A link in an HTML tag that Markdown allows, such as a picture's source for each theme."""
HEADING = re.compile(r"#+ (.*)")
ANCHOR = re.compile(r'<a (?:id|name)="([^"]+)"')
CITED_TEST = re.compile(r"`((?:tests/|…::|::)[^`\s]*)`")
TEST_NAME = re.compile(r"[A-Za-z_]\w*(::[A-Za-z_]\w*)?")


@cache
def tracked() -> frozenset[str]:
    """The files git tracks, so that a link to an ignored file that exists only here fails too."""
    git = shutil.which("git")
    if git is None:
        return frozenset()
    listed = subprocess.run([git, "ls-files", "-z"], cwd=REPO, capture_output=True, check=False)
    if listed.returncode != 0:
        return frozenset()
    return frozenset(name for name in listed.stdout.decode().split("\0") if name)


def _exists(path: str) -> bool:
    """Whether git tracks the file, or a file in the directory, that ``path`` names."""
    files = tracked()
    directory = path.rstrip("/") + "/"
    return path in files or any(name.startswith(directory) for name in files)


def markdown() -> list[str]:
    return sorted(name for name in tracked() if name.endswith(".md"))


def living() -> list[str]:
    """Docs kept true as the code changes; decision records and the changelog are dated."""
    return [
        name
        for name in markdown()
        if name in {"README.md", "CONTRIBUTING.md", "SECURITY.md"}
        or (name.startswith("docs/") and not name.startswith("docs/decisions/"))
    ]


@cache
def anchors(name: str) -> frozenset[str]:
    """GitHub's anchors for a Markdown file's headings, and any explicit ``<a id>``."""
    found: set[str] = set()
    seen: dict[str, int] = {}
    in_code = False
    for line in (REPO / name).read_text().splitlines():
        if line.startswith("```"):
            in_code = not in_code
        heading = None if in_code else HEADING.match(line)
        if heading:
            text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading[1])
            slug = re.sub(r"[^\w\- ]", "", text.replace("`", "").replace("*", "").lower())
            slug = slug.strip().replace(" ", "-")
            count = seen.get(slug, 0)
            seen[slug] = count + 1
            found.add(f"{slug}-{count}" if count else slug)
        found.update(ANCHOR.findall(line))
    return frozenset(found)


def _target(source: str, path: str) -> str | None:
    """The tracked file or directory a relative link names, or None if it leaves the repository."""
    target = (REPO / source).parent / path if path else REPO / source
    try:
        relative = target.resolve().relative_to(REPO)
    except ValueError:
        return None
    return relative.as_posix()


def _resolves(source: str, link: str) -> bool:
    path, _, anchor = link.partition("#")
    target = _target(source, path)
    if target is None or not _exists(target):
        return False
    return not (anchor and target.endswith(".md")) or anchor in anchors(target)


def broken_links(source: str) -> list[str]:
    text = (REPO / source).read_text()
    links = LINK.findall(text) + HTML_LINK.findall(text)
    return [
        link
        for link in links
        if not re.match(r"(https?|mailto):", link) and not _resolves(source, link)
    ]


@cache
def definitions(name: str) -> frozenset[str]:
    """A test file's top-level functions and classes, and each class's methods as ``C::m``."""
    tree = ast.parse((REPO / name).read_text())
    found: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            found.add(node.name)
        elif isinstance(node, ast.ClassDef):
            found.add(node.name)
            found.update(
                f"{node.name}::{item.name}"
                for item in node.body
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
            )
    return frozenset(found)


def _ours(path: str) -> bool:
    """Whether a cited ``tests/`` path is in this repository's own test tree.

    Case studies also name other projects' tests, which usually live under a ``tests/`` of
    their own. A path in one of our test directories is ours whether or not the file exists,
    so a mistyped citation is still reported. A path directly under ``tests/`` is ours only if
    we track that file or directory. Anything else is another project's test, and is not
    checked here.
    """
    rest = path.removeprefix("tests/")
    directory, slash, _ = rest.partition("/")
    if slash:
        return any(name.startswith(f"tests/{directory}/") for name in tracked())
    return _exists(path)


def missing_tests(source: str) -> list[str]:
    """Cited tests that do not exist. ``…::name`` and ``::name`` cite the file named last."""
    missing = []
    last_file: str | None = None
    for cited in CITED_TEST.findall((REPO / source).read_text()):
        if cited.startswith(("…::", "::")):
            path, name = last_file, cited.split("::", 1)[1]
            if not TEST_NAME.fullmatch(name):
                continue  # not a test: an address such as ::1, or an old pytest node ID
            if path is None:
                missing.append(cited)
                continue
        else:
            path, _, name = cited.partition("::")
            if not _ours(path):
                last_file = None
                continue  # another project's test, as a case study names it
            if path.endswith(".py"):
                last_file = path
        if not _defined(path, name):
            missing.append(cited)
    return missing


def _defined(path: str, name: str) -> bool:
    """Whether the cited file exists and, if a test is named, defines it (parameters aside)."""
    if not _exists(path):
        return False
    return not name or re.sub(r"\[.*\]$", "", name) in definitions(path)


FIRST_ADR = "docs/decisions/0001-dependency-free-in-guest-recorder.md"


def test_the_checks_cover_the_documents_that_matter() -> None:
    if not tracked():
        pytest.skip("not a git checkout")
    assert {"README.md", "docs/threat-model.md", FIRST_ADR} <= set(markdown())
    assert {"README.md", "docs/threat-model.md", "docs/model_card.md"} <= set(living())
    assert FIRST_ADR not in living()
    assert "CHANGELOG.md" not in living()


def test_only_this_repository_s_test_tree_is_checked_for_citations() -> None:
    if not tracked():
        pytest.skip("not a git checkout")
    assert _ours("tests/unit/test_docs.py")
    assert _ours("tests/unit/no_such_test_file.py")
    assert _ours("tests/conftest.py")
    assert _ours("tests/security")
    assert not _ours("tests/test_wcraas_common.py")
    assert not _ours("tests/test_wcraas_common.py:20")
    assert not _ours("tests/api/test_api_client.py")


def test_every_decision_record_is_in_the_index() -> None:
    if not tracked():
        pytest.skip("not a git checkout")
    records = sorted(
        name for name in tracked() if re.fullmatch(r"docs/decisions/\d{4}-.+\.md", name)
    )
    index = LINK.findall((REPO / "docs" / "decisions" / "README.md").read_text())
    listed = [f"docs/decisions/{link}" for link in index if re.fullmatch(r"\d{4}-.+\.md", link)]
    assert sorted(listed) == records


def test_every_results_folder_is_in_the_index() -> None:
    if not tracked():
        pytest.skip("not a git checkout")
    folders = {name.split("/")[1] for name in tracked() if re.fullmatch(r"results/[^/]+/.+", name)}
    index = LINK.findall((REPO / "results" / "README.md").read_text(encoding="utf-8"))
    listed = {link.split("/")[0] for link in index if not link.startswith(("http", "#", "."))}
    assert sorted(folders - listed) == [], "add the folder to results/README.md"


def architecture_layout() -> list[str]:
    """The lines of the tree under the architecture page's Layout heading."""
    page = (REPO / "docs" / "architecture.md").read_text(encoding="utf-8")
    block = page.split("## Layout", 1)[1].split("```text\n", 1)[1].split("```", 1)[0]
    return [line for line in block.split("\n") if line]


def test_the_architecture_layout_names_every_package_and_folder() -> None:
    if not tracked():
        pytest.skip("not a git checkout")
    package = "src/orderwitness/"
    parts = [
        name.removeprefix(package).split("/") for name in tracked() if name.startswith(package)
    ]
    ours = {part[0] + ("/" if len(part) > 1 else "") for part in parts}
    ours -= {"__init__.py", "__main__.py", "py.typed"}
    folders = {name.split("/")[0] + "/" for name in tracked() if "/" in name}
    lines = architecture_layout()
    inside = {line.split()[1] for line in lines if line.startswith(("├── ", "└── "))}
    top = {line.split("/")[0] + "/" for line in lines if not line.startswith(("├", "└"))}
    assert sorted(ours ^ inside) == [], "keep the layout in docs/architecture.md to the package"
    assert sorted(folders ^ top) == [], "keep the layout in docs/architecture.md to the folders"


def test_the_documentation_index_links_every_document() -> None:
    if not tracked():
        pytest.skip("not a git checkout")
    documents = {
        name
        for name in markdown()
        if name.startswith("docs/")
        and name != "docs/README.md"
        and not re.fullmatch(r"docs/decisions/\d{4}-.+\.md", name)
    }
    index = LINK.findall((REPO / "docs" / "README.md").read_text(encoding="utf-8"))
    listed = {f"docs/{link.split('#')[0]}" for link in index if not link.startswith(("http", "."))}
    assert sorted(documents - listed) == [], "add the document to docs/README.md"


def test_the_recipes_guide_counts_what_the_recipes_hold() -> None:
    sources = [json.loads(path.read_text()) for path in sorted(REPO.glob("recipes/*/source.json"))]
    guide = (REPO / "recipes" / "README.md").read_text(encoding="utf-8")
    per_python = Counter(source["image"]["base"].split(":")[1].split("-")[0] for source in sources)
    table = dict(re.findall(r"^\| (3\.\d+) \| (\d+) \|$", guide, re.MULTILINE))
    assert {version: int(count) for version, count in table.items()} == per_python
    assert f"| **All** | **{len(sources)}** |" in guide
    screened = sum("screening" in source for source in sources)
    assert f"{screened} recipes come from the pre-registered screening" in guide
    amd64 = sum(source["image"].get("platform") == "linux/amd64" for source in sources)
    assert f"{amd64} are built for `linux/amd64`" in guide


def test_links_in_html_tags_are_checked_too() -> None:
    text = '<img alt="x" src="docs/a.svg"> <source srcset="docs/b.svg"> <a href="c.md#d">c</a>'
    assert HTML_LINK.findall(text) == ["docs/a.svg", "docs/b.svg", "c.md#d"]


@pytest.mark.parametrize("source", markdown())
def test_every_relative_link_points_at_a_tracked_file_and_heading(source: str) -> None:
    assert broken_links(source) == []


@pytest.mark.parametrize("source", living())
def test_every_test_a_living_document_cites_exists(source: str) -> None:
    assert missing_tests(source) == []
