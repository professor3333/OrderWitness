"""A recipe image's inventory as a CycloneDX document, and the packages a scan asks about.

The document depends only on what the recipe pins and on what was read from the image,
never on when or where it was read, apart from the architecture, which it names.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from orderwitness.inventory.reading import Reading

INVENTORY_NAME = "inventory.cdx.json"
PROPERTY = "orderwitness:"
_ARCHITECTURES = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "amd64", "amd64": "amd64"}


class InventoryError(ValueError):
    """An inventory that does not match its recipe, or that cannot be read."""


@dataclass(frozen=True)
class ImageRecipe:
    """What a recipe pins about its image: the inputs an inventory is a function of."""

    name: str
    tag: str
    base: str
    lock: str
    containerfile: str
    platform: str | None
    system: dict[str, str] | None = None
    """The Debian lock and its Containerfile, for a recipe that has them (ADR 0055)."""

    @classmethod
    def load(cls, directory: Path) -> ImageRecipe:
        image = json.loads((directory / "source.json").read_text())["image"]
        return cls(
            name=directory.name,
            tag=image["tag"],
            base=image["base"],
            lock=image["lock"],
            containerfile=image["containerfile"],
            platform=image.get("platform"),
            system=image.get("system"),
        )

    def pins(self, root: Path) -> dict[str, str]:
        """The recipe's image inputs, with the SHA-256 of each file, as recorded properties."""
        system = {}
        if self.system is not None:
            for name in ("lock", "containerfile"):
                system[f"system-{name}"] = self.system[name]
                system[f"system-{name}-sha256"] = _sha256(root / self.system[name])
        return {
            "recipe": self.name,
            "base": self.base,
            "lock": self.lock,
            "lock-sha256": _sha256(root / self.lock),
            "containerfile": self.containerfile,
            "containerfile-sha256": _sha256(root / self.containerfile),
            **system,
        }


@dataclass(frozen=True, order=True)
class Package:
    """A package as OSV knows it: Debian packages by source package and version."""

    ecosystem: str
    name: str
    version: str


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _quoted(text: str) -> str:
    return quote(text, safe=".-_~")


def pypi_name(name: str) -> str:
    """A distribution's name as PyPI compares it (PEP 503): runs of ``-_.`` become one dash."""
    return "-".join(
        part for part in name.lower().replace("_", "-").replace(".", "-").split("-") if part
    )


def purl_name(name: str) -> str:
    """A distribution's name in a package URL: lowercase, with dashes for underscores."""
    return name.lower().replace("_", "-")


def platform_of(machine: str) -> str:
    try:
        return f"linux/{_ARCHITECTURES[machine]}"
    except KeyError:
        raise InventoryError(f"an unknown machine: {machine!r}") from None


def inventory_document(recipe: ImageRecipe, root: Path, reading: Reading) -> dict[str, Any]:
    """The CycloneDX 1.5 inventory of ``recipe``'s image, from ``reading``."""
    platform = platform_of(reading.machine)
    if recipe.platform is not None and recipe.platform != platform:
        raise InventoryError(f"{recipe.name} pins {recipe.platform} but was read on {platform}")
    distro = f"{reading.os.id}-{reading.os.version_id}"
    properties = {
        **recipe.pins(root),
        "platform": platform,
        "python": reading.python,
        "os": f"{reading.os.id} {reading.os.version_id}",
        "inventory-version": str(reading.inventory_version),
    }
    components: list[dict[str, Any]] = []
    for distribution in reading.distributions:
        purl = f"pkg:pypi/{purl_name(distribution.name)}@{_quoted(distribution.version)}"
        components.append(_component(distribution.name, distribution.version, purl, {}))
    for package in reading.debian:
        purl = (
            f"pkg:deb/{reading.os.id}/{package.name}@{_quoted(package.version)}"
            f"?arch={package.architecture}&distro={distro}"
        )
        sources = {"debian-source": package.source, "debian-source-version": package.source_version}
        components.append(_component(package.name, package.version, purl, sources))
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "component": {"type": "container", "bom-ref": "image", "name": recipe.tag},
            "properties": _properties(properties),
        },
        "components": sorted(components, key=lambda component: component["purl"]),
    }


def _component(name: str, version: str, purl: str, extra: dict[str, str]) -> dict[str, Any]:
    component: dict[str, Any] = {
        "type": "library",
        "bom-ref": purl,
        "name": name,
        "version": version,
        "purl": purl,
    }
    if extra:
        component["properties"] = _properties(extra)
    return component


def _properties(values: dict[str, str]) -> list[dict[str, str]]:
    return [{"name": PROPERTY + name, "value": value} for name, value in values.items()]


def render(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def properties(entry: dict[str, Any]) -> dict[str, str]:
    """An entry's OrderWitness properties, without the prefix."""
    return {
        item["name"].removeprefix(PROPERTY): item["value"]
        for item in entry.get("properties", [])
        if item["name"].startswith(PROPERTY)
    }


def stale_pins(document: dict[str, Any], recipe: ImageRecipe, root: Path) -> list[str]:
    """The recipe pins that no longer match the inventory, by name; empty when it is current."""
    recorded = properties(document["metadata"])
    current = recipe.pins(root)
    changed = [name for name, value in current.items() if recorded.get(name) != value]
    changed += [name for name in recorded if name.startswith("system-") and name not in current]
    if document["metadata"]["component"]["name"] != recipe.tag:
        changed.append("tag")
    return changed


def packages(document: dict[str, Any]) -> list[Package]:
    """The packages to ask OSV about: PyPI by name, Debian by source package, each once."""
    found: set[Package] = set()
    os_name, _, os_version = properties(document["metadata"])["os"].partition(" ")
    for component in document["components"]:
        purl: str = component["purl"]
        if purl.startswith("pkg:pypi/"):
            found.add(Package("PyPI", pypi_name(component["name"]), component["version"]))
        elif purl.startswith("pkg:deb/"):
            if os_name != "debian":
                raise InventoryError(f"a Debian package on {os_name!r}: {purl}")
            extra = properties(component)
            found.add(
                Package(
                    f"Debian:{os_version}",
                    extra["debian-source"],
                    extra["debian-source-version"],
                )
            )
        else:
            raise InventoryError(f"a package of an unknown kind: {purl}")
    return sorted(found)
