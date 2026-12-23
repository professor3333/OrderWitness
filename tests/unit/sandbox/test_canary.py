"""The canary runs inside old images: stdlib only, Python 3.6 grammar, nothing sent (ADR 0048)."""

import ast
import importlib.util
import json
import os
import sys
from pathlib import Path
from types import ModuleType

import pytest

from orderwitness import doctor

SOURCE = doctor.CANARY.read_text()


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ow_canary", doctor.CANARY)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CANARY = load()


def test_parses_with_python_3_6_grammar_and_imports_only_the_standard_library() -> None:
    tree = ast.parse(SOURCE, feature_version=(3, 6))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            modules.add(node.module.split(".")[0])
    assert modules <= set(sys.stdlib_module_names)
    assert "__future__" not in modules


def test_a_file_is_written_and_removed_where_it_can_be(tmp_path: Path) -> None:
    assert CANARY._write(str(tmp_path)) == "written"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes through a read-only mode")
def test_a_directory_that_refuses_writes_reports_the_error(tmp_path: Path) -> None:
    tmp_path.chmod(0o555)
    try:
        assert CANARY._write(str(tmp_path)) == "EACCES"
    finally:
        tmp_path.chmod(0o755)


def test_a_cgroup_limit_is_read_from_the_first_file_there(tmp_path: Path) -> None:
    (tmp_path / "pids.max").write_text("128\n")
    assert CANARY._cgroup([str(tmp_path / "missing"), str(tmp_path / "pids.max")]) == "128"
    assert CANARY._cgroup([str(tmp_path / "missing")]) is None


def test_outside_a_guest_the_canary_reports_a_missing_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The negative control: this process has none of the guest's limits."""
    monkeypatch.setattr(CANARY, "_resolves", lambda: "refused")
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "report.json"
    assert CANARY.main(["ow_canary.py", str(out)]) == 0
    report = json.loads(out.read_text())
    assert report["project_write"] == "written"
    check = doctor.boundary("host", lambda image: out.read_bytes())
    assert check.outcome is doctor.Outcome.FAIL
    assert "project_write is 'written', not 'EROFS'" in check.detail
