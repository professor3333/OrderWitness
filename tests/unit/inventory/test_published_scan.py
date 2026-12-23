"""Each published scan is internally consistent, and the first one says what its README says."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from orderwitness.inventory.osv import QUERY_BATCH

ROOT = Path(__file__).resolve().parents[3]
SCANS = sorted(path for path in (ROOT / "results" / "image-scan").iterdir() if path.is_dir())


def report(directory: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((directory / "report.json").read_text())
    return loaded


@pytest.mark.parametrize("directory", SCANS, ids=lambda d: d.name)
def test_a_scan_is_dated_and_its_counts_add_up(directory: Path) -> None:
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", directory.name)
    scan = report(directory)
    assert str(scan["scanned_at"]).startswith(directory.name)
    assert scan["source"] == QUERY_BATCH
    by_ecosystem = scan["by_ecosystem"]
    assert sum(counts["packages"] for counts in by_ecosystem.values()) == scan["packages"]
    affected = scan["affected"]
    assert len(affected) == scan["affected_packages"]
    for entry in affected:
        assert entry["advisories"]
        assert entry["recipes"] == sorted(entry["recipes"])
        ids = [advisory["id"] for advisory in entry["advisories"]]
        assert ids == sorted(ids)
    by_recipe = scan["by_recipe"]
    assert len(by_recipe) == scan["recipes"]
    assert all((ROOT / "recipes" / name / "source.json").is_file() for name in by_recipe)


def test_the_first_scan_matches_its_readme() -> None:
    scan = report(ROOT / "results" / "image-scan" / "2026-12-23")
    assert (scan["recipes"], scan["packages"], scan["affected_packages"]) == (86, 680, 232)
    assert scan["by_ecosystem"] == {
        "Debian:11": {"packages": 74, "affected_packages": 22, "advisories": 67},
        "Debian:12": {"packages": 90, "affected_packages": 47, "advisories": 447},
        "Debian:13": {"packages": 61, "affected_packages": 27, "advisories": 264},
        "PyPI": {"packages": 455, "affected_packages": 136, "advisories": 557},
    }
    flagged = {
        (entry["name"], entry["version"]): len(entry["advisories"]) for entry in scan["affected"]
    }
    assert flagged[("pillow", "8.4.0")] == 95
    assert flagged[("django", "3.2.12")] == 50
    for tool in ("pip", "setuptools", "wheel"):
        holders = {r for e in scan["affected"] if e["name"] == tool for r in e["recipes"]}
        assert len(holders) == 86
