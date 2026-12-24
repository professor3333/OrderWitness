"""The README's figures are drawn from the committed records, and agree with its results."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from xml.dom import minidom

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "docs" / "assets"
README = ROOT / "README.md"
FIGURES = ("arms", "numbers", "pipeline")


def drawing() -> ModuleType:
    spec = importlib.util.spec_from_file_location("render_figures", ASSETS / "render_figures.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look their module up while they are made
    spec.loader.exec_module(module)
    return module


def test_each_figure_is_the_drawing_of_the_records() -> None:
    drawn = drawing().figures()
    assert sorted(drawn) == sorted(
        f"{name}-{theme}.svg" for name in FIGURES for theme in ("light", "dark")
    )
    for name, svg in drawn.items():
        committed = (ASSETS / name).read_text(encoding="utf-8")
        assert committed == svg, f"{name}: redraw with uv run python docs/assets/render_figures.py"


def test_each_headline_number_is_also_in_the_readme_results() -> None:
    readme = README.read_text(encoding="utf-8")
    for stat in drawing().numbers():
        assert stat.readme in readme, stat


def test_the_readme_shows_each_figure_in_both_themes() -> None:
    readme = README.read_text(encoding="utf-8")
    for name in FIGURES:
        for theme in ("light", "dark"):
            minidom.parse(str(ASSETS / f"{name}-{theme}.svg"))  # noqa: S318 - our own drawing
        assert f'srcset="docs/assets/{name}-dark.svg"' in readme
        assert f'src="docs/assets/{name}-light.svg"' in readme


def test_the_latest_hosted_record_is_the_last_of_the_latest_day() -> None:
    def row(record: str, run: int | None = 1) -> dict[str, object]:
        return {"record": record, "run": run}

    rows = [
        row("2026-12-07-github-hosted"),
        row("2026-12-23-github-hosted-3"),
        row("2026-12-23-github-hosted"),
        row("2026-12-23-github-hosted-2"),
        row("2026-12-24-development-machine", None),
    ]
    assert drawing().latest_hosted(rows)["record"] == "2026-12-23-github-hosted-3"
