import ast
import textwrap
from pathlib import Path

import pytest

from orderwitness.context.writes import ModuleReading, SourceReader, StateWrite, WriteKind

SOURCE = """
import os
import settings
from os import environ, putenv
from unittest import mock
from unittest.mock import patch

CONFIG = {}
COUNT = 0


def _set_helper_key():
    os.environ["HELPER_KEY"] = "h"


def test_literal_keys():
    os.environ["SET_KEY"] = "secret-value"
    environ["FROM_IMPORT"] = "1"
    del os.environ["DELETED"]
    os.environ.pop("POPPED", None)
    os.environ.setdefault("DEFAULTED", "1")
    os.putenv("PUT", "1")
    putenv("PUT_IMPORTED", "1")
    os.environ.update({"UPDATED": "1"}, )
    os.environ.update(KEYWORD="1")


def test_computed_keys(prefix):
    os.environ[prefix + "X"] = "1"
    os.environ.update(other)
    os.environ.clear()


@mock.patch.dict(os.environ, {"DECORATED": "1"})
def test_restored_by_decorator():
    os.environ["INSIDE_DECORATED"] = "1"


def test_restored_by_context(monkeypatch):
    with patch.dict("os.environ", {}):
        os.environ["INSIDE_WITH"] = "1"
    monkeypatch.setenv("MONKEYPATCHED", "1")
    os.environ["AFTER_WITH"] = "1"


def test_shared_objects():
    settings.enabled = True
    settings.CACHE["key"] = 1
    setattr(settings, "flag", 1)
    CONFIG["mode"] = "on"


def test_global_rebinding():
    global COUNT
    COUNT = 2


def test_locals_and_self_are_not_shared(self):
    settings = object()
    settings.enabled = True
    self.value = 1
    CONFIG = {}
    CONFIG["x"] = 1


def test_nested_blocks(flag):
    if flag:
        os.environ["IN_IF"] = "1"
    for _ in range(2):
        os.environ["IN_FOR"] = "1"
    try:
        pass
    except ValueError:
        os.environ["IN_EXCEPT"] = "1"
    finally:
        os.environ["IN_FINALLY"] = "1"
    with open(__file__):
        os.environ["IN_PLAIN_WITH"] = "1"
    value = os.environ.setdefault("IN_IFEXP", "1") if flag else None


def test_calls_helper():
    _set_helper_key()
    assert "NAMED_BY_VICTIM" != "other"


class Base:
    def _method_helper(self):
        os.environ["METHOD_HELPER"] = "1"

    def test_inherited(self):
        self._method_helper()


class TestChild(Base):
    class TestInner:
        def test_nested(self):
            os.environ["NESTED"] = "1"


@pytest.mark.parametrize("n", [1, 2])
def test_parametrized(n):
    os.environ["PARAM"] = "1"


class TestWithSetup:
    @classmethod
    def setup_class(cls):
        os.environ["CLASS_SETUP"] = "1"

    def setup_method(self):
        settings.os.environ["THROUGH_MODULE"] = "1"

    def test_relies_on_setup(self):
        assert True


class TestInheritsSetup(TestWithSetup):
    def test_inherited_setup(self):
        assert True
"""


@pytest.fixture
def reader(tmp_path: Path) -> SourceReader:
    project = tmp_path / "project"
    (project / "tests").mkdir(parents=True)
    (project / "tests" / "test_state.py").write_text(textwrap.dedent(SOURCE))
    return SourceReader(project)


def writes(reader: SourceReader, name: str) -> list[tuple[WriteKind, str | None]]:
    result = reader.read(f"tests/test_state.py::{name}")
    assert result.found, result.note
    return [(w.kind, w.target) for w in result.writes]


def test_literal_environment_keys_are_named(reader: SourceReader) -> None:
    keys = [
        target for kind, target in writes(reader, "test_literal_keys") if kind is WriteKind.ENV_KEY
    ]
    assert keys == [
        "SET_KEY",
        "FROM_IMPORT",
        "DELETED",
        "POPPED",
        "DEFAULTED",
        "PUT",
        "PUT_IMPORTED",
        "UPDATED",
        "KEYWORD",
    ]


def test_values_are_never_recorded(reader: SourceReader) -> None:
    result = reader.read("tests/test_state.py::test_literal_keys")
    assert all("secret-value" not in w.model_dump_json() for w in result.writes)
    assert set(StateWrite.model_fields) == {"kind", "target", "line", "via"}


def test_computed_and_bulk_changes_are_flagged(reader: SourceReader) -> None:
    assert writes(reader, "test_computed_keys") == [(WriteKind.ENV_COMPUTED, None)] * 3


def test_restored_environment_changes_are_ignored(reader: SourceReader) -> None:
    assert writes(reader, "test_restored_by_decorator") == []
    assert writes(reader, "test_restored_by_context") == [(WriteKind.ENV_KEY, "AFTER_WITH")]


def test_shared_objects_and_module_globals(reader: SourceReader) -> None:
    assert writes(reader, "test_shared_objects") == [
        (WriteKind.IMPORTED_ATTRIBUTE, "settings.enabled"),
        (WriteKind.IMPORTED_ATTRIBUTE, "settings.CACHE[]"),
        (WriteKind.IMPORTED_ATTRIBUTE, "settings.flag"),
        (WriteKind.MODULE_GLOBAL, "CONFIG"),
    ]
    assert writes(reader, "test_global_rebinding") == [(WriteKind.MODULE_GLOBAL, "COUNT")]


def test_locals_self_and_shadowed_names_are_not_shared_state(reader: SourceReader) -> None:
    assert writes(reader, "test_locals_and_self_are_not_shared") == []


def test_writes_inside_nested_blocks_and_expressions_are_found(reader: SourceReader) -> None:
    assert [t for _, t in writes(reader, "test_nested_blocks")] == [
        "IN_IF",
        "IN_FOR",
        "IN_EXCEPT",
        "IN_FINALLY",
        "IN_PLAIN_WITH",
        "IN_IFEXP",
    ]


def test_one_hop_into_helpers_and_inherited_methods(reader: SourceReader) -> None:
    result = reader.read("tests/test_state.py::test_calls_helper")
    assert [(w.target, w.via) for w in result.writes] == [("HELPER_KEY", "_set_helper_key")]
    assert "NAMED_BY_VICTIM" in result.strings
    inherited = reader.read("tests/test_state.py::TestChild::test_inherited")
    assert [(w.target, w.via) for w in inherited.writes] == [("METHOD_HELPER", "_method_helper")]


def test_setup_that_runs_before_the_test_is_read_too(reader: SourceReader) -> None:
    for name in ("TestWithSetup::test_relies_on_setup", "TestInheritsSetup::test_inherited_setup"):
        result = reader.read(f"tests/test_state.py::{name}")
        assert [(w.kind, w.target, w.via) for w in result.writes] == [
            (WriteKind.ENV_KEY, "CLASS_SETUP", "setup_class"),
            (WriteKind.ENV_KEY, "THROUGH_MODULE", "setup_method"),
        ]


def test_module_setup_counts_for_every_test_in_the_module(reader: SourceReader) -> None:
    (reader.project / "tests" / "test_module_setup.py").write_text(
        textwrap.dedent(
            """
            import os

            def setUpModule():
                os.environ["MODULE_SETUP"] = "1"

            def test_plain():
                pass
            """
        )
    )
    result = reader.read("tests/test_module_setup.py::test_plain")
    assert [(w.target, w.via) for w in result.writes] == [("MODULE_SETUP", "setUpModule")]


def test_nested_classes_and_parametrized_ids(reader: SourceReader) -> None:
    assert writes(reader, "TestChild::TestInner::test_nested") == [(WriteKind.ENV_KEY, "NESTED")]
    assert writes(reader, "test_parametrized[2-x]") == [(WriteKind.ENV_KEY, "PARAM")]


@pytest.mark.parametrize(
    ("nodeid", "note"),
    [
        ("tests/test_state.py::test_absent", "definition not found"),
        ("tests/test_state.py::NoClass::test_x", "definition not found"),
        ("tests/missing.py::test_x", "file not found"),
        ("tests/broken.py::test_x", "does not parse"),
        ("../outside.py::test_x", "outside the project"),
        ("tests/escape.py::test_x", "outside the project"),
        ("tests/test_state.py", "not a test function"),
    ],
)
def test_unreadable_tests_say_why(
    reader: SourceReader, tmp_path: Path, nodeid: str, note: str
) -> None:
    (reader.project / "tests" / "broken.py").write_text("def test_x(:\n")
    outside = tmp_path / "outside.py"
    outside.write_text("import os\ndef test_x():\n    os.environ['X'] = '1'\n")
    (reader.project / "tests" / "escape.py").symlink_to(outside)
    result = reader.read(nodeid)
    assert not result.found
    assert result.note is not None
    assert note in result.note


READS = """
import os
import pkg
from os import environ
from os import getenv as lookup


def reads():
    a = os.environ["A"]
    b = os.environ.get("B", "default")
    c = os.getenv("C")
    d = lookup("D")
    if "E" in os.environ and "F" not in environ:
        pass
    g = pkg.os.environ.get("G")
    os.environ["W"] = "written, not read"
    computed = os.environ[a]
    os.environ.get(b)

    def nested():
        return os.getenv("NESTED")

    return helper("H_KEY", "not an identifier!")
"""


def test_a_module_reading_finds_literal_environment_reads_in_order() -> None:
    tree = ast.parse(READS)
    reading = ModuleReading(tree)
    reads = next(n for n in tree.body if isinstance(n, ast.FunctionDef))
    assert [(r.key, r.line) for r in reading.env_reads(reads)] == [
        ("A", 9),
        ("B", 10),
        ("C", 11),
        ("D", 12),
        ("E", 13),
        ("F", 13),
        ("G", 15),
    ]
    assert [(w.kind, w.target) for w in reading.writes(reads)] == [(WriteKind.ENV_KEY, "W")]
    nested = next(n for n in reads.body if isinstance(n, ast.FunctionDef))
    assert [r.key for r in reading.env_reads(nested)] == ["NESTED"]


def test_a_module_reading_lists_the_identifier_like_strings_a_function_mentions() -> None:
    tree = ast.parse(READS)
    reads = next(n for n in tree.body if isinstance(n, ast.FunctionDef))
    names = ("A", "B", "C", "D", "E", "F", "G", "H_KEY", "W", "default")
    assert ModuleReading(tree).names(reads) == names
