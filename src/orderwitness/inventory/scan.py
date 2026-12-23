"""A dated scan of every recipe inventory: which packages OSV lists advisories for, and where."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from orderwitness.inventory.document import Package
from orderwitness.inventory.osv import QUERY_BATCH, Advisory

SCAN_VERSION = 1


def scan_report(
    inventories: Mapping[str, Sequence[Package]],
    found: Mapping[Package, Sequence[Advisory]],
    *,
    scanned_at: str,
    client: str,
) -> dict[str, Any]:
    """The report of one scan: totals, each recipe's counts, and every affected package."""
    holders: dict[Package, list[str]] = defaultdict(list)
    for recipe in sorted(inventories):
        for package in inventories[recipe]:
            holders[package].append(recipe)
    missing = set(holders) - set(found)
    if missing:
        raise ValueError(f"{len(missing)} packages were never asked about")
    affected = [package for package in sorted(holders) if found[package]]
    by_recipe = {
        recipe: {
            "packages": len(set(packages)),
            "affected_packages": sum(1 for package in set(packages) if found[package]),
            "advisories": _counts(
                (package.ecosystem, advisory.id)
                for package in set(packages)
                for advisory in found[package]
            ),
        }
        for recipe, packages in sorted(inventories.items())
    }
    return {
        "scan_version": SCAN_VERSION,
        "scanned_at": scanned_at,
        "source": QUERY_BATCH,
        "client": client,
        "recipes": len(inventories),
        "packages": len(holders),
        "affected_packages": len(affected),
        "by_ecosystem": {
            ecosystem: {
                "packages": sum(1 for package in holders if package.ecosystem == ecosystem),
                "affected_packages": sum(1 for p in affected if p.ecosystem == ecosystem),
                "advisories": len(
                    {a.id for p in affected if p.ecosystem == ecosystem for a in found[p]}
                ),
            }
            for ecosystem in sorted({package.ecosystem for package in holders})
        },
        "by_recipe": by_recipe,
        "affected": [
            {
                "ecosystem": package.ecosystem,
                "name": package.name,
                "version": package.version,
                "recipes": holders[package],
                "advisories": [{"id": a.id, "modified": a.modified} for a in found[package]],
            }
            for package in affected
        ],
    }


def _counts(pairs: Any) -> dict[str, int]:
    """Distinct advisory IDs per ecosystem."""
    seen: dict[str, set[str]] = defaultdict(set)
    for ecosystem, advisory in pairs:
        seen[ecosystem].add(advisory)
    return {ecosystem: len(ids) for ecosystem, ids in sorted(seen.items())}
