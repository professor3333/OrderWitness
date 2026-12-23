"""The inventory script runs inside old images: stdlib only, Python 3.6 grammar, metadata only."""

import ast
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import ValidationError

from orderwitness.inventory.reading import GUEST_SCRIPT, OperatingSystem, Reading

SOURCE = GUEST_SCRIPT.read_text()


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ow_inventory", GUEST_SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GUEST = load()


def test_parses_with_python_3_6_grammar_and_imports_only_the_standard_library() -> None:
    tree = ast.parse(SOURCE, feature_version=(3, 6))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            assert node.level == 0
            modules.add(node.module.split(".")[0])
    assert modules <= set(sys.stdlib_module_names)
    assert "__future__" not in modules


def dist_info(site: Path, folder: str, name: str, version: str) -> None:
    (site / folder).mkdir(parents=True)
    body = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\nName: not-a-header\n"
    (site / folder / "METADATA").write_text(body)


def test_distributions_come_from_dist_info_and_both_kinds_of_egg_info(tmp_path: Path) -> None:
    site = tmp_path / "site"
    dist_info(site, "pytest-6.2.5.dist-info", "pytest", "6.2.5")
    (site / "configobj-5.0.6.egg-info").mkdir()
    (site / "configobj-5.0.6.egg-info" / "PKG-INFO").write_text("Name: configobj\nVersion: 5.0.6\n")
    (site / "six-1.16.0.egg-info").write_text("Metadata-Version: 1.0\nName: six\nVersion: 1.16.0\n")
    assert GUEST.distributions([str(site)]) == [
        {"name": "configobj", "version": "5.0.6"},
        {"name": "pytest", "version": "6.2.5"},
        {"name": "six", "version": "1.16.0"},
    ]


def test_the_first_directory_on_the_path_wins_and_names_compare_as_pypi_does(
    tmp_path: Path,
) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    dist_info(first, "Zope_Interface-5.0.dist-info", "Zope_Interface", "5.0")
    dist_info(second, "zope.interface-4.0.dist-info", "zope.interface", "4.0")
    paths = [str(tmp_path / "missing"), str(tmp_path / "python36.zip"), str(first), str(second)]
    assert GUEST.distributions(paths) == [{"name": "Zope_Interface", "version": "5.0"}]


def test_metadata_without_a_name_or_version_is_left_out(tmp_path: Path) -> None:
    site = tmp_path / "site"
    (site / "broken-1.0.dist-info").mkdir(parents=True)
    (site / "broken-1.0.dist-info" / "METADATA").write_text("Metadata-Version: 2.1\nName: broken\n")
    (site / "empty-1.0.dist-info").mkdir()
    assert GUEST.distributions([str(site)]) == []


STATUS = """\
Package: bsdutils
Status: install ok installed
Architecture: arm64
Source: util-linux (2.38.1-5+deb12u1)
Version: 1:2.38.1-5+deb12u1
Description: basic utilities from 4.4BSD-Lite
 This package contains the bare minimum of BSD utilities.

Package: libc6
Status: install ok installed
Architecture: arm64
Source: glibc
Version: 2.36-9+deb12u8

Package: removed-tool
Status: deinstall ok config-files
Architecture: arm64
Version: 1.0


Package: base-files
Status: install ok installed
Architecture: arm64
Version: 12.4+deb12u7

Status: install ok installed
Version: 0.1
"""


def test_installed_debian_packages_with_their_source_package_and_its_version(
    tmp_path: Path,
) -> None:
    status = tmp_path / "status"
    status.write_text(STATUS)
    assert GUEST.debian_packages(str(status)) == [
        {
            "name": "base-files",
            "version": "12.4+deb12u7",
            "architecture": "arm64",
            "source": "base-files",
            "source_version": "12.4+deb12u7",
        },
        {
            "name": "bsdutils",
            "version": "1:2.38.1-5+deb12u1",
            "architecture": "arm64",
            "source": "util-linux",
            "source_version": "2.38.1-5+deb12u1",
        },
        {
            "name": "libc6",
            "version": "2.36-9+deb12u8",
            "architecture": "arm64",
            "source": "glibc",
            "source_version": "2.36-9+deb12u8",
        },
    ]
    assert GUEST.debian_packages(str(tmp_path / "no-dpkg")) == []


def test_the_script_writes_a_reading_the_controller_accepts(tmp_path: Path) -> None:
    site, status, release = tmp_path / "site", tmp_path / "status", tmp_path / "os-release"
    dist_info(site, "pytest-6.2.5.dist-info", "pytest", "6.2.5")
    status.write_text(STATUS)
    release.write_text('PRETTY_NAME="Debian GNU/Linux 12 (bookworm)"\nID=debian\nVERSION_ID="12"\n')
    output = tmp_path / "out.json"
    command = [sys.executable, "-I", str(GUEST_SCRIPT), str(output)]
    subprocess.run([*command, str(status), str(release), str(site)], check=True)
    reading = Reading.model_validate_json(output.read_bytes())
    assert reading.os == OperatingSystem(id="debian", version_id="12")
    assert [d.name for d in reading.distributions] == ["pytest"]
    assert [p.name for p in reading.debian] == ["base-files", "bsdutils", "libc6"]
    assert json.loads(output.read_text())["inventory_version"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"extra": True},
        {"distributions": [{"name": "../escape", "version": "1"}]},
        {"distributions": [{"name": "ok", "version": "1 && reboot"}]},
        {"machine": ""},
        {"inventory_version": 2},
    ],
)
def test_a_reading_that_is_not_what_the_script_writes_is_refused(change: dict[str, object]) -> None:
    reading = {
        "inventory_version": 1,
        "python": "3.8.20",
        "machine": "aarch64",
        "os": {"id": "debian", "version_id": "12"},
        "distributions": [],
        "debian": [],
    }
    Reading.model_validate_json(json.dumps(reading))
    with pytest.raises(ValidationError):
        Reading.model_validate_json(json.dumps({**reading, **change}))
