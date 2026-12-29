"""An inventory depends only on the recipe's pins and the reading, and names packages exactly."""

import dataclasses
import json
from pathlib import Path

import pytest

from orderwitness.inventory.document import (
    ImageRecipe,
    InventoryError,
    Package,
    inventory_document,
    packages,
    pypi_name,
    render,
    stale_pins,
)
from orderwitness.inventory.reading import Reading

READING = Reading.model_validate_json(
    json.dumps(
        {
            "inventory_version": 1,
            "python": "3.8.20",
            "machine": "aarch64",
            "os": {"id": "debian", "version_id": "12"},
            "distributions": [
                {"name": "PyYAML", "version": "5.3.1"},
                {"name": "zope.interface", "version": "5.4.0"},
                {"name": "typing_extensions", "version": "4.1.1+local"},
            ],
            "debian": [
                {
                    "name": "bsdutils",
                    "version": "1:2.38.1-5+deb12u1",
                    "architecture": "arm64",
                    "source": "util-linux",
                    "source_version": "2.38.1-5+deb12u1",
                },
                {
                    "name": "mount",
                    "version": "2.38.1-5+deb12u1",
                    "architecture": "arm64",
                    "source": "util-linux",
                    "source_version": "2.38.1-5+deb12u1",
                },
            ],
        }
    )
)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "recipes" / "demo").mkdir(parents=True)
    (tmp_path / "images" / "guest").mkdir(parents=True)
    (tmp_path / "recipes" / "demo" / "requirements.txt").write_text("pyyaml==5.3.1 --hash=...\n")
    (tmp_path / "images" / "guest" / "Containerfile").write_text("FROM ${BASE_IMAGE}\n")
    image = {
        "containerfile": "images/guest/Containerfile",
        "base": "python:3.8-slim@sha256:" + "1" * 64,
        "lock": "recipes/demo/requirements.txt",
        "tag": "orderwitness-guest:demo-0000000",
    }
    (tmp_path / "recipes" / "demo" / "source.json").write_text(json.dumps({"image": image}))
    return tmp_path


def recipe(root: Path) -> ImageRecipe:
    return ImageRecipe.load(root / "recipes" / "demo")


def test_the_document_names_the_image_its_pins_and_where_it_was_read(root: Path) -> None:
    document = inventory_document(recipe(root), root, READING)
    assert document["bomFormat"] == "CycloneDX"
    assert document["specVersion"] == "1.5"
    assert document["metadata"]["component"]["name"] == "orderwitness-guest:demo-0000000"
    recorded = {p["name"]: p["value"] for p in document["metadata"]["properties"]}
    assert recorded["orderwitness:base"] == "python:3.8-slim@sha256:" + "1" * 64
    assert recorded["orderwitness:lock"] == "recipes/demo/requirements.txt"
    assert len(recorded["orderwitness:lock-sha256"]) == 64
    assert recorded["orderwitness:platform"] == "linux/arm64"
    assert recorded["orderwitness:os"] == "debian 12"
    assert "timestamp" not in document["metadata"]
    assert "serialNumber" not in document


def test_package_urls_follow_the_purl_rules_for_names_and_versions(root: Path) -> None:
    document = inventory_document(recipe(root), root, READING)
    assert [component["purl"] for component in document["components"]] == [
        "pkg:deb/debian/bsdutils@1%3A2.38.1-5%2Bdeb12u1?arch=arm64&distro=debian-12",
        "pkg:deb/debian/mount@2.38.1-5%2Bdeb12u1?arch=arm64&distro=debian-12",
        "pkg:pypi/pyyaml@5.3.1",
        "pkg:pypi/typing-extensions@4.1.1%2Blocal",
        "pkg:pypi/zope.interface@5.4.0",
    ]
    bsdutils = document["components"][0]
    assert bsdutils["name"] == "bsdutils"
    assert bsdutils["version"] == "1:2.38.1-5+deb12u1"
    assert bsdutils["properties"] == [
        {"name": "orderwitness:debian-source", "value": "util-linux"},
        {"name": "orderwitness:debian-source-version", "value": "2.38.1-5+deb12u1"},
    ]


def test_reading_the_same_image_twice_gives_the_same_bytes(root: Path) -> None:
    reordered = READING.model_copy(update={"distributions": READING.distributions[::-1]})
    first = render(inventory_document(recipe(root), root, READING))
    assert render(inventory_document(recipe(root), root, reordered)) == first
    assert first.endswith("}\n")


def test_an_image_read_on_another_platform_than_the_recipe_pins_is_refused(root: Path) -> None:
    pinned = dataclasses.replace(recipe(root), platform="linux/amd64")
    with pytest.raises(InventoryError, match="pins linux/amd64 but was read on linux/arm64"):
        inventory_document(pinned, root, READING)


def test_a_changed_lock_base_containerfile_or_tag_makes_the_inventory_stale(root: Path) -> None:
    document = inventory_document(recipe(root), root, READING)
    assert stale_pins(document, recipe(root), root) == []
    (root / "recipes" / "demo" / "requirements.txt").write_text("pyyaml==6.0 --hash=...\n")
    (root / "images" / "guest" / "Containerfile").write_text("FROM ${BASE_IMAGE}\nUSER 0\n")
    source = root / "recipes" / "demo" / "source.json"
    changed = json.loads(source.read_text())
    changed["image"]["base"] = "python:3.8-slim@sha256:" + "2" * 64
    changed["image"]["tag"] = "orderwitness-guest:demo-1111111"
    source.write_text(json.dumps(changed))
    assert stale_pins(document, recipe(root), root) == [
        "base",
        "lock-sha256",
        "containerfile-sha256",
        "tag",
    ]


def test_osv_is_asked_about_debian_source_packages_once_and_pypi_names_as_pep_503_has_them(
    root: Path,
) -> None:
    assert packages(inventory_document(recipe(root), root, READING)) == [
        Package("Debian:12", "util-linux", "2.38.1-5+deb12u1"),
        Package("PyPI", "pyyaml", "5.3.1"),
        Package("PyPI", "typing-extensions", "4.1.1+local"),
        Package("PyPI", "zope-interface", "5.4.0"),
    ]


@pytest.mark.parametrize(
    ("name", "normalized"),
    [("Foo__Bar", "foo-bar"), ("a.b-c_d", "a-b-c-d"), ("Django", "django")],
)
def test_pypi_names_are_normalized_as_pep_503_says(name: str, normalized: str) -> None:
    assert pypi_name(name) == normalized


def test_a_system_lock_is_pinned_and_leaves_other_recipes_pins_as_they_were(root: Path) -> None:
    before = recipe(root)
    document = inventory_document(before, root, READING)
    assert not any(name.startswith("system-") for name in before.pins(root))
    lock = root / "recipes" / "demo" / "system.lock"
    lock.write_text("# one\n")
    (root / "images" / "guest" / "System.Containerfile").write_text("FROM ${BASE_IMAGE}\n")
    system = {
        "lock": "recipes/demo/system.lock",
        "containerfile": "images/guest/System.Containerfile",
    }
    added = dataclasses.replace(before, system=system)
    assert "system-lock" in stale_pins(document, added, root)
    document = inventory_document(added, root, READING)
    assert stale_pins(document, added, root) == []
    lock.write_text("# two\n")
    assert stale_pins(document, added, root) == ["system-lock-sha256"]
    assert "system-lock" in stale_pins(document, before, root)
