from pathlib import Path

import pytest

from orderwitness.cli import main
from orderwitness.sandbox import LocalRunner
from tests.conftest import GuestInterpreter
from tests.integration.projects import (
    POLLUTER,
    SRC_POLLUTER,
    SRC_UNRELATED,
    SRC_VICTIM,
    UNRELATED,
    VICTIM,
)


def test_collects_node_ids_in_natural_order_without_running(
    runner: LocalRunner, env_polluter: Path
) -> None:
    result = runner.collect(env_polluter)
    assert result.complete, result.output_tail
    assert result.nodeids == (POLLUTER, UNRELATED, VICTIM)
    assert result.collect_errors == ()


def test_collection_can_be_limited_to_paths(runner: LocalRunner, env_polluter: Path) -> None:
    assert runner.collect(env_polluter, ["test_settings.py"]).nodeids == (
        POLLUTER,
        UNRELATED,
        VICTIM,
    )


def test_collection_errors_are_reported(runner: LocalRunner, tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / "pytest.ini").write_text("[pytest]\n")
    (project / "test_ok.py").write_text("def test_ok():\n    pass\n")
    (project / "test_broken.py").write_text("import module_that_does_not_exist\n")
    result = runner.collect(project)
    assert not result.complete
    assert result.collect_errors == ("test_broken.py",)


@pytest.mark.parametrize("bad", ["../outside", "/abs/path", "-k", "tests/a.py::test_x", " pad"])
def test_rejects_unsafe_collection_paths(runner: LocalRunner, env_polluter: Path, bad: str) -> None:
    with pytest.raises(ValueError, match=r"relative project path|node ID|padded|start with"):
        runner.collect(env_polluter, [bad])


def test_a_src_package_collects_only_with_its_source_root(
    guest: GuestInterpreter, src_layout: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    collect = ["collect", f"--project={src_layout}", "--unsandboxed-local"]
    collect.append(f"--python={guest.python}")
    assert main(collect) == 1
    capsys.readouterr()
    assert main([*collect, "--source-root=src"]) == 0
    assert capsys.readouterr().out.splitlines() == [SRC_POLLUTER, SRC_UNRELATED, SRC_VICTIM]
    assert main([*collect, "--source-root=lib"]) == 2
    assert "source root not found in the project: lib" in capsys.readouterr().err
