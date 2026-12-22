"""The code index: every definition of a tree's own Python files, read and never run."""

import hashlib
import os
from pathlib import Path

import pytest

from orderwitness.context.index import (
    DefinitionKind,
    SourceRefusedError,
    build_index,
    checked_source,
    secret_looking,
)

PACKAGE = """import os

SETTING = 1


def read_home():
    return os.environ.get("APP_HOME")


def defined(name):
    return name in os.environ
"""

TESTS = """import os

import pkg


class TestApp:
    def setUp(self):
        self.ready = True

    def test_writer(self):
        os.environ["APP_HOME"] = "/srv/app"

    def test_reader(self):
        assert pkg.defined("APP_HOME")

    @staticmethod
    def helper():
        def inner():
            return os.getenv("INNER")
        return inner


def test_settings():
    pkg.SETTING = 2
"""

CONFTEST = """import pytest


@pytest.fixture
def home(tmp_path):
    return tmp_path


@pytest.fixture(autouse=True)
def clean():
    yield
"""


def project(root: Path) -> Path:
    files = {
        "pkg/__init__.py": PACKAGE,
        "tests/test_app.py": TESTS,
        "tests/conftest.py": CONFTEST,
        "tests/fake_secrets.py": "TOKEN = 'not a real one'\n",
        "pkg/auth.py": "def login():\n    pass\n",
        "broken.py": "def (:\n",
        "build/generated.py": "def generated():\n    pass\n",
        ".venv/lib/vendored.py": "def vendored():\n    pass\n",
        "pkg.egg-info/meta.py": "def meta():\n    pass\n",
        "notes.txt": "not python\n",
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    os.symlink(root / "pkg" / "__init__.py", root / "linked.py")
    return root


def test_every_definition_is_indexed_with_its_kind_lines_and_facts(tmp_path: Path) -> None:
    index = build_index(project(tmp_path))
    found = {(d.path, d.qualname): d for d in index.definitions}
    assert list(found) == [
        ("pkg/__init__.py", "read_home"),
        ("pkg/__init__.py", "defined"),
        ("pkg/auth.py", "login"),
        ("tests/conftest.py", "home"),
        ("tests/conftest.py", "clean"),
        ("tests/test_app.py", "TestApp"),
        ("tests/test_app.py", "TestApp.setUp"),
        ("tests/test_app.py", "TestApp.test_writer"),
        ("tests/test_app.py", "TestApp.test_reader"),
        ("tests/test_app.py", "TestApp.helper"),
        ("tests/test_app.py", "TestApp.helper.inner"),
        ("tests/test_app.py", "test_settings"),
    ]
    kinds = {qualname: d.kind for (_, qualname), d in found.items()}
    assert kinds["home"] is kinds["clean"] is DefinitionKind.FIXTURE
    assert kinds["TestApp"] is DefinitionKind.CLASS
    assert kinds["TestApp.setUp"] is DefinitionKind.SETUP
    assert kinds["TestApp.test_writer"] is kinds["test_settings"] is DefinitionKind.TEST
    assert kinds["read_home"] is kinds["TestApp.helper.inner"] is DefinitionKind.FUNCTION

    writer = found[("tests/test_app.py", "TestApp.test_writer")]
    assert (writer.start_line, writer.end_line, writer.env_writes) == (10, 11, ("APP_HOME",))
    assert writer.test_id == "tests/test_app.py::TestApp::test_writer"
    assert found[("tests/test_app.py", "test_settings")].attribute_writes == ("pkg.SETTING",)
    assert found[("pkg/__init__.py", "read_home")].env_reads == ("APP_HOME",)
    assert found[("tests/test_app.py", "TestApp.test_reader")].names == ("APP_HOME",)
    helper = found[("tests/test_app.py", "TestApp.helper")]
    assert (helper.start_line, helper.env_reads) == (16, ())
    assert found[("tests/test_app.py", "TestApp.helper.inner")].env_reads == ("INNER",)
    assert found[("tests/conftest.py", "clean")].start_line == 9


def test_the_index_lists_each_file_and_why_some_have_no_entries(tmp_path: Path) -> None:
    root = project(tmp_path)
    index = build_index(root)
    assert [(f.path, f.note) for f in index.files] == [
        ("broken.py", "does not parse under this Python"),
        ("pkg/__init__.py", None),
        ("pkg/auth.py", None),
        ("tests/conftest.py", None),
        ("tests/fake_secrets.py", "its path looks like a secret"),
        ("tests/test_app.py", None),
    ]
    blob = hashlib.sha256((root / "tests" / "test_app.py").read_bytes()).hexdigest()
    assert index.files[-1].blob == blob
    assert [f.path for f in index.unsupported] == ["broken.py", "tests/fake_secrets.py"]


def test_the_same_tree_gives_the_same_index(tmp_path: Path) -> None:
    first = build_index(project(tmp_path / "a"))
    second = build_index(project(tmp_path / "b"))
    assert first == second
    assert first.tree == second.tree
    (tmp_path / "b" / "pkg" / "__init__.py").write_text(PACKAGE + "\n")
    changed = build_index(tmp_path / "b")
    assert changed.tree != first.tree
    assert changed.definitions[0].blob != first.definitions[0].blob


def test_a_checked_source_is_the_blob_the_index_saw(tmp_path: Path) -> None:
    root = project(tmp_path)
    index = build_index(root)
    writer = next(d for d in index.definitions if d.qualname == "TestApp.test_writer")
    assert checked_source(root, writer.path, writer.blob) == TESTS.encode()
    (root / "tests" / "test_app.py").write_text(TESTS.replace("/srv/app", "/srv/other"))
    with pytest.raises(SourceRefusedError, match="has changed") as stale:
        checked_source(root, writer.path, writer.blob)
    assert stale.value.code == "STALE"
    (root / "tests" / "test_app.py").unlink()
    with pytest.raises(SourceRefusedError, match="no longer in the tree") as gone:
        checked_source(root, writer.path, writer.blob)
    assert gone.value.code == "STALE"


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("../outside.py", "not a path inside the tree"),
        ("/etc/passwd.py", "not a path inside the tree"),
        ("linked.py", "goes through a link"),
        ("build/generated.py", "not an indexed source file"),
        ("notes.txt", "not an indexed source file"),
        ("tests/fake_secrets.py", "named like a secret"),
        ("tests", "not an indexed source file"),
    ],
)
def test_a_path_that_may_not_be_shown_is_denied(tmp_path: Path, path: str, message: str) -> None:
    root = project(tmp_path)
    with pytest.raises(SourceRefusedError, match=message) as denied:
        checked_source(root, path, "0" * 64)
    assert denied.value.code == "DENIED"


def test_a_directory_reached_through_a_link_is_denied(tmp_path: Path) -> None:
    root = project(tmp_path / "project")
    os.symlink(root / "pkg", root / "alias")
    assert all(not f.path.startswith("alias/") for f in build_index(root).files)
    blob = hashlib.sha256(PACKAGE.encode()).hexdigest()
    with pytest.raises(SourceRefusedError, match="goes through a link"):
        checked_source(root, "alias/__init__.py", blob)


@pytest.mark.parametrize(
    "path",
    [
        "secrets.py",
        "config/secrets/settings.py",
        "credentials.py",
        "db_password.py",
        "privateKey.py",
        "api_key.py",
        "APIKey.py",
        "aws_access_key.py",
        "auth_token.py",
    ],
)
def test_a_path_naming_a_store_of_secrets_looks_like_one(path: str) -> None:
    assert secret_looking(path)


@pytest.mark.parametrize(
    "path",
    [
        "authnzerver/__init__.py",
        "auth.py",
        "api/auth/v1/auth.py",
        "tests/test_auth.py",
        "vcdriver/session.py",
        "easypy/tokens.py",
        "tokendito/helpers.py",
        "keyboard.py",
        "passthrough.py",
    ],
)
def test_code_named_after_what_it_handles_does_not(path: str) -> None:
    assert not secret_looking(path)


def test_an_old_file_s_invalid_escapes_are_not_reported(
    tmp_path: Path, recwarn: pytest.WarningsRecorder
) -> None:
    (tmp_path / "old.py").write_text('def pattern():\n    return "\\d+\\s"\n')
    index = build_index(tmp_path)
    assert [d.qualname for d in index.definitions] == ["pattern"]
    assert not [w for w in recwarn if issubclass(w.category, SyntaxWarning)]
