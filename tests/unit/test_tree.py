import json
import shutil
import subprocess
from pathlib import Path

import pytest

from orderwitness.tree import tree_digest

REPO = Path(__file__).resolve().parents[2]
PIPELINE = "find . -type f -print0 | LC_ALL=C sort -z | xargs -0 shasum -a 256 | shasum -a 256"


def shell_digest(root: Path) -> str:
    out = subprocess.run(  # noqa: S602 - fixed pipeline, the reference implementation
        PIPELINE, shell=True, cwd=root, capture_output=True, text=True, check=True
    )
    return out.stdout.split()[0]


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    (root / "pkg" / "sub").mkdir(parents=True)
    (root / "README.md").write_text("hello\n")
    (root / ".hidden").write_text("dotfile\n")
    (root / "pkg" / "__init__.py").write_text("")
    (root / "pkg" / "sub" / "data.bin").write_bytes(bytes(range(256)) * 300)
    (root / "Z-upper-sorts-before-lower").write_text("z\n")
    (root / "pkg" / "link").symlink_to(root / "README.md")
    return root


@pytest.mark.skipif(shutil.which("shasum") is None, reason="shasum is not installed")
def test_matches_the_recipe_shell_pipeline(tree: Path) -> None:
    result = tree_digest(tree)
    assert result.sha256 == shell_digest(tree)
    assert result.files == 5  # the symlink is not a regular file


def test_changes_when_any_byte_changes(tree: Path) -> None:
    before = tree_digest(tree).sha256
    (tree / "pkg" / "sub" / "data.bin").write_bytes(b"different")
    assert tree_digest(tree).sha256 != before


def test_changes_when_a_file_is_renamed(tree: Path) -> None:
    before = tree_digest(tree).sha256
    (tree / "README.md").rename(tree / "README.txt")
    assert tree_digest(tree).sha256 != before


@pytest.mark.parametrize(
    "recipe", sorted(p.name for p in (REPO / "recipes").iterdir() if p.is_dir())
)
def test_reproduces_the_digest_recorded_in_each_recipe(recipe: str) -> None:
    source = json.loads((REPO / "recipes" / recipe / "source.json").read_text())
    workspace = REPO / "workspaces" / recipe
    if not workspace.is_dir():
        pytest.skip(f"workspaces/{recipe} has not been fetched")
    result = tree_digest(workspace)
    assert (result.sha256, result.files) == (source["tree"]["sha256"], source["tree"]["files"])
