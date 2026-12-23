"""ow-curate inventory writes or checks each recipe's inventory; ow-curate scan reports on them."""

import json
from pathlib import Path

import pytest

from orderwitness.console import EXIT_INFRASTRUCTURE, EXIT_NEGATIVE, EXIT_OK, EXIT_USAGE
from orderwitness.curation import cli
from orderwitness.curation.cli import main
from orderwitness.inventory.document import Package
from orderwitness.inventory.osv import Advisory
from orderwitness.inventory.reading import Reading
from orderwitness.sandbox import ContainerRunner, ContainerRunnerError

READING = {
    "inventory_version": 1,
    "python": "3.8.20",
    "machine": "aarch64",
    "os": {"id": "debian", "version_id": "12"},
    "distributions": [{"name": "PyYAML", "version": "5.3.1"}],
    "debian": [
        {
            "name": "libc6",
            "version": "2.36-9+deb12u8",
            "architecture": "arm64",
            "source": "glibc",
            "source_version": "2.36-9+deb12u8",
        }
    ],
}


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "images" / "guest").mkdir(parents=True)
    (tmp_path / "images" / "guest" / "Containerfile").write_text("FROM ${BASE_IMAGE}\n")
    for name in ("alpha", "beta"):
        recipe = tmp_path / "recipes" / name
        recipe.mkdir(parents=True)
        (recipe / "requirements.txt").write_text(f"{name}==1.0\n")
        image = {
            "containerfile": "images/guest/Containerfile",
            "base": "python:3.8-slim@sha256:" + "1" * 64,
            "lock": f"recipes/{name}/requirements.txt",
            "tag": f"orderwitness-guest:{name}-0000000",
        }
        (recipe / "source.json").write_text(json.dumps({"image": image}))
    return tmp_path


@pytest.fixture
def images(monkeypatch: pytest.MonkeyPatch) -> dict[str, dict[str, object] | None]:
    """What each image tag reads as; None for an image that is not built."""
    readings: dict[str, dict[str, object] | None] = {
        "orderwitness-guest:alpha-0000000": READING,
        "orderwitness-guest:beta-0000000": READING,
    }

    def read(runner: ContainerRunner) -> Reading:
        reading = readings[runner.image]
        if reading is None:
            raise ContainerRunnerError(f"image not found: {runner.image}\nmore detail")
        return Reading.model_validate_json(json.dumps(reading))

    monkeypatch.setattr(cli, "read_image", read)
    return readings


def inventory(root: Path, name: str) -> Path:
    return root / "recipes" / name / "inventory.cdx.json"


def test_every_recipe_gets_its_inventory_and_a_second_reading_is_the_same(
    root: Path, images: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["inventory", "--root", str(root), "--jobs", "2"]) == EXIT_OK
    assert capsys.readouterr().out.splitlines() == [
        "alpha: wrote recipes/alpha/inventory.cdx.json "
        "(1 Python distributions, 1 Debian packages, linux/arm64)",
        "beta: wrote recipes/beta/inventory.cdx.json "
        "(1 Python distributions, 1 Debian packages, linux/arm64)",
    ]
    written = inventory(root, "alpha").read_text()
    assert main(["inventory", "--root", str(root), "--check"]) == EXIT_OK
    assert "alpha: same as recipes/alpha/inventory.cdx.json" in capsys.readouterr().out
    assert inventory(root, "alpha").read_text() == written


def test_a_check_writes_nothing_and_fails_on_an_inventory_that_differs(
    root: Path, images: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["inventory", "--root", str(root), "--check", "alpha"]) == EXIT_NEGATIVE
    assert capsys.readouterr().out.splitlines() == [
        "alpha: DIFFERS from recipes/alpha/inventory.cdx.json",
        "1 of 1 inventories differ from their images",
    ]
    assert not inventory(root, "alpha").exists()


def test_an_image_that_is_not_built_is_named_and_the_others_still_written(
    root: Path, images: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    images["orderwitness-guest:beta-0000000"] = None
    assert main(["inventory", "--root", str(root)]) == EXIT_INFRASTRUCTURE
    out = capsys.readouterr().out
    assert "beta: NOT READ: image not found: orderwitness-guest:beta-0000000\n" in out
    assert "1 of 2 images could not be read; build them first" in out
    assert inventory(root, "alpha").is_file()
    assert not inventory(root, "beta").exists()


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["gamma"], "no such recipe: gamma"),
        (["--jobs", "0"], "--jobs must be at least 1"),
    ],
)
def test_an_unknown_recipe_or_no_jobs_is_a_usage_error(
    root: Path,
    images: dict[str, object],
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    message: str,
) -> None:
    assert main(["inventory", "--root", str(root), *argv]) == EXIT_USAGE
    assert message in capsys.readouterr().err


def test_a_scan_asks_about_every_package_once_and_writes_a_dated_report(
    root: Path,
    images: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    main(["inventory", "--root", str(root)])
    asked: list[list[Package]] = []

    def answer(packages: list[Package]) -> dict[Package, tuple[Advisory, ...]]:
        asked.append(packages)
        known = {"pyyaml": (Advisory("PYSEC-2021-142", "2024-06-01T00:00:00Z"),)}
        return {package: known.get(package.name, ()) for package in packages}

    monkeypatch.setattr(cli, "advisories", answer)
    capsys.readouterr()
    out = tmp_path / "scan" / "report.json"
    assert main(["scan", "--root", str(root), "--out", str(out)]) == EXIT_OK
    assert asked == [
        [Package("Debian:12", "glibc", "2.36-9+deb12u8"), Package("PyPI", "pyyaml", "5.3.1")]
    ]
    report = json.loads(out.read_text())
    assert report["recipes"] == 2
    assert [(a["name"], a["recipes"]) for a in report["affected"]] == [
        ("pyyaml", ["alpha", "beta"])
    ]
    assert capsys.readouterr().out.splitlines() == [
        "asking OSV about 2 packages from 2 inventories",
        "  Debian:12: 0 of 1 packages have advisories (0 advisories)",
        "  PyPI: 1 of 1 packages have advisories (1 advisories)",
        f"wrote {out}",
    ]


def test_a_scan_refuses_a_missing_or_stale_inventory(
    root: Path, images: dict[str, object], capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    out = str(tmp_path / "report.json")
    assert main(["scan", "--root", str(root), "--out", out]) == EXIT_USAGE
    assert "alpha has no inventory; run ow-curate inventory" in capsys.readouterr().err
    main(["inventory", "--root", str(root)])
    (root / "recipes" / "beta" / "requirements.txt").write_text("beta==2.0\n")
    assert main(["scan", "--root", str(root), "--out", out]) == EXIT_USAGE
    assert "beta's inventory is stale (lock-sha256)" in capsys.readouterr().err
