"""The README's terminal demo: a real recorded run, rendered without changing what it printed."""

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType
from typing import Any
from xml.dom import minidom

ASSETS = Path(__file__).resolve().parents[2] / "docs" / "assets"
CAST = ASSETS / "demo-parse-it.cast.json"
SVG = ASSETS / "demo-parse-it.svg"
KEYFRAMES = re.compile(r"@keyframes ([sow]\d+)\{((?:[\d.]+%\{opacity:[01]\})+)\}")
STOP = re.compile(r"([\d.]+)%\{opacity:([01])\}")


def renderer() -> ModuleType:
    spec = importlib.util.spec_from_file_location("render_demo", ASSETS / "render_demo.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cast() -> list[dict[str, Any]]:
    loaded: list[dict[str, Any]] = json.loads(CAST.read_text(encoding="utf-8"))
    return loaded


def test_the_published_demo_is_the_rendering_of_its_recording() -> None:
    assert SVG.read_text(encoding="utf-8") == renderer().render(cast())


def test_the_recording_is_one_clean_run_that_holds_no_path_of_the_machine() -> None:
    steps = cast()
    assert [step["command"].split()[:2] for step in steps] == [
        ["ow-verifier", "init"],
        ["ow", "investigate"],
        ["ow-verifier", "verify"],
        ["ow", "export"],
        ["ow", "replay"],
        ["ow", "investigate"],
    ]
    assert all(step["exit"] == 0 for step in steps)
    text = json.dumps(steps)
    assert not re.search(r"/(Users|home|private|tmp|var)/", text)
    printed = {step["command"].split()[1]: [line for _, line in step["lines"]] for step in steps}
    assert "verifier: MECHANISM SUPPORTED" in printed["verify"]
    assert "replay: REPRODUCED" in printed["replay"]
    last = [line for _, line in steps[-1]["lines"]]
    assert any("probes: 0 paid, 5 from the record" in line for line in last)


def test_the_terminal_shows_one_scene_at_a_time_and_output_after_its_command() -> None:
    svg = SVG.read_text(encoding="utf-8")
    minidom.parseString(svg)  # noqa: S318 - our own generated file
    stops = {
        name: [(float(p), int(o)) for p, o in STOP.findall(body)]
        for name, body in KEYFRAMES.findall(svg)
    }
    scenes = len(cast())
    assert {f"s{n}" for n in range(scenes)} | {f"o{n}" for n in range(scenes)} <= set(stops)

    def opacity(name: str, percent: float) -> int:
        return [value for at, value in stops[name] if at <= percent][-1]

    first_shown: dict[int, float] = {}
    for tenth in range(1000):
        percent = tenth / 10
        visible = [n for n in range(scenes) if opacity(f"s{n}", percent)]
        assert len(visible) <= 1, percent
        for n in range(scenes):
            assert not (opacity(f"o{n}", percent) and opacity(f"w{n}", percent)), percent
            if opacity(f"o{n}", percent):
                assert opacity(f"s{n}", percent), percent
                first_shown.setdefault(n, percent)
    assert sorted(first_shown) == list(range(scenes))
    assert [first_shown[n] for n in range(scenes)] == sorted(first_shown.values())


def test_lines_fit_the_terminal() -> None:
    module = renderer()
    for step in cast():
        assert all(len(line) <= module.COLUMNS for line in module.wrap_command(step["command"]))
    assert module.cut("x" * 150) == "x" * (module.COLUMNS - 1) + "…"
    assert module.cut("short") == "short"
