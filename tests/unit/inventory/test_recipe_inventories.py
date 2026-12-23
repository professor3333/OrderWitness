"""Every recipe carries the inventory of its image, and it still matches what the recipe pins."""

import json
import re
from pathlib import Path

import pytest

from orderwitness.inventory.document import (
    INVENTORY_NAME,
    ImageRecipe,
    packages,
    properties,
    pypi_name,
    stale_pins,
)

ROOT = Path(__file__).resolve().parents[3]
RECIPES = sorted(d for d in (ROOT / "recipes").iterdir() if (d / "source.json").is_file())
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", re.MULTILINE)


def test_every_recipe_has_an_inventory() -> None:
    assert len(RECIPES) == 86
    assert [d.name for d in RECIPES if not (d / INVENTORY_NAME).is_file()] == []


@pytest.mark.parametrize("directory", RECIPES, ids=lambda d: d.name)
def test_the_inventory_matches_the_recipe_and_holds_every_locked_package(
    directory: Path,
) -> None:
    recipe = ImageRecipe.load(directory)
    document = json.loads((directory / INVENTORY_NAME).read_text())
    assert stale_pins(document, recipe, ROOT) == [], "re-read it with ow-curate inventory"
    recorded = properties(document["metadata"])
    if recipe.platform is not None:
        assert recorded["platform"] == recipe.platform
    installed = {
        pypi_name(component["name"]): component["version"]
        for component in document["components"]
        if component["purl"].startswith("pkg:pypi/")
    }
    locked = {pypi_name(name): version for name, version in PIN.findall(recipe_lock(recipe))}
    assert locked
    assert locked.items() <= installed.items()
    assert packages(document)


def recipe_lock(recipe: ImageRecipe) -> str:
    return (ROOT / recipe.lock).read_text()
