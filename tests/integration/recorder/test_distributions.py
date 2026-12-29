"""The recorder names the project's own installed packages, and a replay shows them as installed."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from orderwitness.recorder.events import SessionStart, parse_events
from orderwitness.sandbox import LocalRunner
from tests.conftest import GuestInterpreter
from tests.integration.recorder.conftest import RunRecorded

SUITE = {"test_ok.py": "def test_ok():\n    pass\n"}
LOOKS_ITSELF_UP = """\
try:
    from importlib.metadata import version
except ImportError:
    from pkg_resources import get_distribution

    def version(name):
        return get_distribution(name).version

__version__ = version("ow-greeter")


def test_version():
    assert __version__ == "1.4"
"""


def distributions(raw: bytes) -> tuple[str, ...]:
    start = parse_events(raw)[0]
    assert isinstance(start, SessionStart)
    return start.distributions


def installed(site: Path, name: str, version: str, source: Path | None) -> None:
    folder = site / f"{name.replace('-', '_')}-{version}.dist-info"
    folder.mkdir(parents=True)
    (folder / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\nVersion: 9 in the text\n"
    )
    if source is not None:
        url = {"url": source.as_uri(), "dir_info": {"editable": True}}
        (folder / "direct_url.json").write_text(json.dumps(url))


def test_a_package_installed_from_the_project_is_named_and_others_are_not(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    site = tmp_path / "site"
    installed(site, "ow-greeter", "1.4", tmp_path / "project")
    installed(site, "ow-member", "0.2", tmp_path / "project" / "packages" / "member")
    installed(site, "ow-elsewhere", "3.0", tmp_path / "other")
    installed(site, "ow-from-an-index", "5.0", None)
    run = run_recorded(SUITE, starting_path=[str(site)])
    assert run.returncode == 0, run.output
    assert distributions(run.raw) == ("ow-greeter==1.4", "ow-member==0.2")


def test_an_older_editable_install_is_named_by_its_folder_in_the_checkout(
    run_recorded: RunRecorded,
) -> None:
    info = "Metadata-Version: 1.0\nName: ow-greeter\nVersion: 1.4\n"
    run = run_recorded({**SUITE, "src/ow_greeter.egg-info/PKG-INFO": info}, starting_path=["src"])
    assert run.returncode == 0, run.output
    assert distributions(run.raw) == ("ow-greeter==1.4",)


def test_unreadable_metadata_is_left_out_and_a_plain_run_names_nothing(
    run_recorded: RunRecorded, tmp_path: Path
) -> None:
    broken = tmp_path / "site" / "broken-1.dist-info"
    broken.mkdir(parents=True)
    (broken / "direct_url.json").write_text("[]")
    installed(tmp_path / "site", "ow-odd", "1 0", tmp_path / "project")
    run = run_recorded(SUITE, starting_path=[str(tmp_path / "site")])
    assert run.returncode == 0, run.output
    assert "distributions" not in run.events[0]


@pytest.mark.parametrize(("declared", "collects"), [(("ow-greeter==1.4",), True), ((), False)])
def test_a_replay_shows_the_package_as_installed(
    guest: GuestInterpreter, tmp_path: Path, declared: tuple[str, ...], collects: bool
) -> None:
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    (tmp_path / "test_itself.py").write_text(LOOKS_ITSELF_UP)
    runner = replace(LocalRunner(python=guest.python), distributions=declared)
    receipt = runner.run(tmp_path, ["test_itself.py::test_version"])
    assert (receipt.exit_code == 0) is collects
