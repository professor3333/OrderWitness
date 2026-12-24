"""Draw the README's figures: the five arms, the headline numbers and the steps of a job.

usage: uv run python docs/assets/render_figures.py

Each figure is written twice, for GitHub's light and dark themes. The numbers are read from
the committed records, the ones the evidence explorer lists: the screening ledger, the signed
verdicts, the latest clean-machine reproduction and the boundary probes. A test keeps the
pictures equal to what the records say, and each number in the README's results.
"""

from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

from orderwitness import explorer

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "docs" / "assets"
PROBES = ROOT / "tests" / "integration" / "container" / "test_boundary.py"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
MONO_EM = 0.6
"""The width of a monospace character, in ems: chips are sized from their text."""
SANS_EM = 0.53
"""A generous average width of a bold sans-serif character, in ems, for sizing pills."""
WRAP_EM = 0.5
"""The average width of a regular sans-serif character, in ems, for wrapping captions."""
HOSTED = re.compile(r"(\d{4}-\d{2}-\d{2})-github-hosted(?:-(\d+))?")


@dataclass(frozen=True)
class Theme:
    name: str
    card: str
    border: str
    tile: str
    text: str
    muted: str
    lane: str
    blue: str
    green: str
    red: str
    amber: str
    purple: str
    blue_soft: str
    green_soft: str
    red_soft: str
    amber_soft: str


LIGHT = Theme(
    name="light",
    card="#ffffff",
    border="#d0d7de",
    tile="#f6f8fa",
    text="#1f2328",
    muted="#59636e",
    lane="#afb8c1",
    blue="#0969da",
    green="#1a7f37",
    red="#cf222e",
    amber="#9a6700",
    purple="#8250df",
    blue_soft="#ddf4ff",
    green_soft="#dafbe1",
    red_soft="#ffebe9",
    amber_soft="#fff8c5",
)
DARK = Theme(
    name="dark",
    card="#0d1117",
    border="#30363d",
    tile="#161b22",
    text="#e6edf3",
    muted="#9198a1",
    lane="#3d444d",
    blue="#58a6ff",
    green="#3fb950",
    red="#f85149",
    amber="#d29922",
    purple="#a371f7",
    blue_soft="#13233a",
    green_soft="#12261e",
    red_soft="#301b1f",
    amber_soft="#272215",
)
THEMES = (LIGHT, DARK)


def _text(
    x: float,
    y: float,
    content: str,
    *,
    size: int,
    fill: str,
    weight: int = 400,
    mono: bool = False,
    anchor: str = "start",
) -> str:
    family = MONO if mono else SANS
    bold = f' font-weight="{weight}"' if weight != 400 else ""
    end = f' text-anchor="{anchor}"' if anchor != "start" else ""
    return (
        f'<text x="{x:g}" y="{y:g}" font-family="{family}" font-size="{size}"{bold}{end} '
        f'fill="{fill}">{escape(content)}</text>'
    )


def _svg(width: int, height: int, title: str, body: list[str]) -> str:
    label = escape(title)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{label}">\n'
        f"<title>{label}</title>\n" + "\n".join(body) + "\n</svg>\n"
    )


def _check(x: float, y: float, color: str) -> str:
    """A tick 16 pixels wide whose left edge is ``x`` and centre line ``y``."""
    return (
        f'<path d="M {x:g} {y:g} l 5 5 l 11 -11" fill="none" stroke="{color}" '
        'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def _cross(x: float, y: float, color: str) -> str:
    """A cross 12 pixels wide whose left edge is ``x`` and centre line ``y``."""
    return (
        f'<path d="M {x:g} {y - 6:g} l 12 12 M {x + 12:g} {y - 6:g} l -12 12" fill="none" '
        f'stroke="{color}" stroke-width="3" stroke-linecap="round"/>'
    )


# The five arms -----------------------------------------------------------------------------

ARMS = (
    ("alone", "the victim on its own", (), True, "passes"),
    ("pair", "the polluter, then the victim", ("P",), False, "fails as it did in CI"),
    ("restore", "one value put back first", ("P", "restore TEST_ENV"), True, "passes: rescued"),
    ("sham", "the same hook, a placebo key", ("P", "restore a placebo key"), False, "still fails"),
    ("transfer", "only the value, no polluter", ("set TEST_ENV from a donor",), False,
     "fails the same way"),
)  # fmt: skip
"""Each arm: its name, what runs, what comes before the victim, and what the victim does."""


def arms(theme: Theme) -> str:
    """The five arms of a mechanism check, as the verifier runs them."""
    width, height = 1280, 692
    t = theme
    body = [
        "<defs>"
        f'<marker id="arrow-{t.name}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto"><path d="M 0 0 L 10 5 L 0 10 z" fill="{t.muted}"/>'
        "</marker></defs>",
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="{t.card}" '
        f'stroke="{t.border}" stroke-width="2"/>',
        _text(56, 70, "One claim, five controlled runs", size=32, fill=t.text, weight=700),
        _text(
            56,
            106,
            "Each arm runs three times, every time in a fresh container. "
            "Shown for parse_it's claim, env:TEST_ENV.",
            size=20,
            fill=t.muted,
        ),
    ]
    for x, letter, fill, meaning in (
        (1016, "P", t.amber, "polluter"),
        (1124, "V", t.purple, "victim"),
    ):
        body.append(f'<circle cx="{x + 13}" cy="64" r="13" fill="{fill}"/>')
        body.append(_text(x + 13, 69.5, letter, size=14, fill=t.card, weight=700, anchor="middle"))
        body.append(_text(x + 34, 70, meaning, size=18, fill=t.muted))
    top, pitch = 150, 82
    for index, (name, what, before, passes, outcome) in enumerate(ARMS):
        cy = top + pitch * index + pitch / 2
        if index:
            body.append(
                f'<line x1="56" y1="{top + pitch * index}" x2="1224" y2="{top + pitch * index}" '
                f'stroke="{t.border}" stroke-width="1"/>'
            )
        body.append(_text(56, cy - 5, name, size=24, fill=t.blue, weight=700, mono=True))
        body.append(_text(56, cy + 22, what, size=17, fill=t.muted))
        body.append(
            f'<rect x="330" y="{cy - 28:g}" width="490" height="56" rx="28" fill="none" '
            f'stroke="{t.lane}" stroke-width="1.5" stroke-dasharray="5 5"/>'
        )
        x = 352.0
        for step in (*before, "V"):
            if x > 352:
                body.append(
                    f'<line x1="{x + 8:g}" y1="{cy:g}" x2="{x + 40:g}" y2="{cy:g}" '
                    f'stroke="{t.muted}" stroke-width="2" marker-end="url(#arrow-{t.name})"/>'
                )
                x += 52
            if step in {"P", "V"}:
                fill = t.amber if step == "P" else t.purple
                body.append(f'<circle cx="{x + 19:g}" cy="{cy:g}" r="19" fill="{fill}"/>')
                body.append(
                    _text(x + 19, cy + 7, step, size=19, fill=t.card, weight=700, anchor="middle")
                )
                x += 38
            else:
                chip = len(step) * 17 * MONO_EM + 40
                body.append(
                    f'<rect x="{x:g}" y="{cy - 18:g}" width="{chip:g}" height="36" rx="18" '
                    f'fill="{t.blue_soft}" stroke="{t.blue}" stroke-width="1.5"/>'
                )
                body.append(_text(x + 18, cy + 6, step, size=17, fill=t.blue, mono=True))
                x += chip
        color, soft = (t.green, t.green_soft) if passes else (t.red, t.red_soft)
        pill = len(outcome) * 19 * SANS_EM + 66
        body.append(
            f'<rect x="870" y="{cy - 20:g}" width="{pill:g}" height="40" rx="20" fill="{soft}"/>'
        )
        body.append(_check(888, cy, color) if passes else _cross(890, cy, color))
        body.append(_text(916, cy + 7, outcome, size=19, fill=color, weight=600))
        body.append(_text(1224, cy + 6, "3/3", size=18, fill=t.muted, mono=True, anchor="end"))
    for x, color, soft, head, line in (
        (56, t.green, t.green_soft, "All 15 runs agree",
         "mechanism supported, signed by the independent verifier"),
        (648, t.amber, t.amber_soft, "Any run disagrees",
         "order witness only: the pair stands, the cause stays empty"),
    ):  # fmt: skip
        body.append(f'<rect x="{x}" y="584" width="576" height="76" rx="14" fill="{soft}"/>')
        body.append(_text(x + 24, 616, head, size=20, fill=color, weight=700))
        body.append(_text(x + 24, 643, line, size=17, fill=t.text))
    title = (
        "The five arms of a mechanism check, three fresh runs each: the victim alone passes; "
        "after the polluter it fails as in CI; with TEST_ENV restored first it passes; with a "
        "placebo key restored it still fails; with only TEST_ENV set from a donor run it fails "
        "the same way. All 15 agreeing gives mechanism supported, signed by the independent "
        "verifier; otherwise order witness only, with the cause left empty."
    )
    return _svg(width, height, title, body)


# The steps of a job ------------------------------------------------------------------------

STEPS = (
    ("confirm", "The victim passes alone and fails in the captured order, 3 of 3 each."),
    ("search", "Order-preserving delta debugging narrows the order to one polluter."),
    ("witness", "The polluter, run right before the victim, breaks it 3 of 3 times."),
    ("explain", "Restore one value the polluter changed at a time, until one rescues the victim."),
    ("verify", "A separate verifier, with its own key and seed, runs the five arms and signs."),
)
"""Each step: its name and what must hold before the next one runs."""
ENDINGS = (
    ("inconclusive", "none",
     "the victim fails alone, or the captured order passes, so nothing is claimed"),
    ("order witness", "amber",
     "the pair reproduces, but no value passes every control, so the cause stays empty"),
    ("mechanism supported", "green",
     "restore, sham and transfer all agree in 15 of 15 runs, and the verifier signs"),
)  # fmt: skip
"""Where a job can end: the verdict, its colour and what it means."""


def pipeline(theme: Theme) -> str:
    """The steps from a red CI run to a signed verdict, and where a job can end."""
    width, height = 1280, 596
    t = theme
    left, card, gap, top, tall = 56, 204, 37, 150, 180
    body = [
        "<defs>"
        f'<marker id="step-{t.name}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" '
        f'markerHeight="7" orient="auto"><path d="M 0 0 L 10 5 L 0 10 z" fill="{t.muted}"/>'
        "</marker></defs>",
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="{t.card}" '
        f'stroke="{t.border}" stroke-width="2"/>',
        _text(56, 70, "From a red CI run to a signed verdict", size=32, fill=t.text, weight=700),
        _text(
            56,
            106,
            "Each step runs in fresh containers and must hold before the next one starts.",
            size=20,
            fill=t.muted,
        ),
    ]
    for index, (name, what) in enumerate(STEPS):
        x = left + index * (card + gap)
        if index:
            body.append(
                f'<line x1="{x - gap + 6}" y1="{top + 40}" x2="{x - 6}" y2="{top + 40}" '
                f'stroke="{t.muted}" stroke-width="2" marker-end="url(#step-{t.name})"/>'
            )
        verifier = index == len(STEPS) - 1
        body.append(
            f'<rect x="{x}" y="{top}" width="{card}" height="{tall}" rx="14" fill="{t.tile}" '
            f'stroke="{t.purple if verifier else t.border}" stroke-width="1.5"/>'
        )
        body.append(f'<circle cx="{x + 30}" cy="{top + 40}" r="16" fill="{t.blue}"/>')
        body.append(
            _text(
                x + 30, top + 46, str(index + 1), size=17, fill=t.card, weight=700, anchor="middle"
            )
        )
        body.append(_text(x + 56, top + 47, name, size=22, fill=t.blue, weight=700, mono=True))
        for row, line in enumerate(_wrap(what, 16, card - 40)):
            body.append(_text(x + 20, top + 88 + row * 23, line, size=16, fill=t.text))
    band = top + tall + 18
    job = 4 * card + 3 * gap
    body.append(
        f'<rect x="{left}" y="{band}" width="{job}" height="58" rx="12" fill="{t.blue_soft}" '
        f'stroke="{t.blue}" stroke-width="1.5"/>'
    )
    body.append(
        _text(left + 22, band + 25, "ow investigate", size=18, fill=t.blue, weight=700, mono=True)
    )
    body.append(
        _text(
            left + 22,
            band + 47,
            "one job: every replay is reserved and paid for in the ledger, and a crash resumes it",
            size=16,
            fill=t.text,
        )
    )
    x = left + 4 * (card + gap)
    body.append(
        f'<rect x="{x}" y="{band}" width="{card}" height="58" rx="12" fill="{t.tile}" '
        f'stroke="{t.purple}" stroke-width="1.5"/>'
    )
    body.append(
        _text(x + 20, band + 25, "ow-verifier", size=18, fill=t.purple, weight=700, mono=True)
    )
    body.append(_text(x + 20, band + 47, "its own key and seed", size=16, fill=t.text))
    row = band + 98
    body.append(_text(56, row, "Where a job can end", size=20, fill=t.text, weight=700))
    wide = (width - 2 * left - 2 * 24) / 3
    for index, (verdict, accent, meaning) in enumerate(ENDINGS):
        x = left + index * (wide + 24)
        color = t.muted if accent == "none" else getattr(t, accent)
        soft = t.tile if accent == "none" else getattr(t, f"{accent}_soft")
        body.append(
            f'<rect x="{x:g}" y="{row + 18}" width="{wide:g}" height="96" rx="14" fill="{soft}" '
            f'stroke="{t.border if accent == "none" else soft}" stroke-width="1.5"/>'
        )
        body.append(_text(x + 22, row + 52, verdict, size=19, fill=color, weight=700))
        for line_no, line in enumerate(_wrap(meaning, 16, wide - 44)):
            body.append(_text(x + 22, row + 78 + line_no * 22, line, size=16, fill=t.text))
    title = (
        "The steps from a red CI run to a signed verdict: confirm the incident, search for the "
        "polluter, witness the pair, explain it by restoring one value at a time, then have the "
        "separate verifier run the five arms and sign. The first four steps are one ledger job, "
        "ow investigate. A job ends inconclusive, as an order witness, or as a supported "
        "mechanism signed by the verifier."
    )
    return _svg(width, height, title, body)


# The headline numbers ----------------------------------------------------------------------


@dataclass(frozen=True)
class Stat:
    value: int
    total: int | None
    caption: str
    accent: str
    readme: str
    """How the README's results state the same number, so a test can find it there."""


def latest_hosted(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The latest reproduction on a hosted runner: by date, then by the day's number.

    A day's first record has no number, so sorting the names would put it after the third.
    """
    hosted = []
    for row in rows:
        match = HOSTED.fullmatch(row["record"])
        if match and row["run"]:
            hosted.append(((match[1], int(match[2] or 1)), row))
    return max(hosted, key=lambda pair: pair[0])[1]


def numbers(results: Path = ROOT / "results", probes: Path = PROBES) -> tuple[Stat, ...]:
    """The headline numbers, each read from the committed records."""
    screened = [row for row in explorer.screening(results) if row["status"] != "duplicate"]
    reproduced = sum(row["status"] == "reproduced" for row in screened)
    signed = explorer.verdicts(results)
    supported = {row["repository"] for row in signed if row["verdict"] == "mechanism_supported"}
    controls = [row for row in signed if row["role"] == "control"]
    accepted = sum(row["verdict"] == "mechanism_supported" for row in controls)
    latest = latest_hosted(explorer.reproductions(results))
    probe_text = next(
        node.value.value
        for node in ast.parse(probes.read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "PROBES" for target in node.targets)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )
    boundaries = sum(line.startswith("def test_") for line in probe_text.splitlines())
    return (
        Stat(reproduced, len(screened), "recorded pairs reproduce in their full repositories",
             "blue", f"**{reproduced} of {len(screened)}**"),
        Stat(len(supported), None, "repositories with a mechanism the verifier signed", "green",
             f"**{len(supported)}** repositories"),
        Stat(accepted, len(controls), "near-miss controls accepted as a cause", "green",
             f"**{accepted} of {len(controls)}**"),
        Stat(latest["reproduced"], latest["bundles"], "bundles reproduced on a clean GitHub runner",
             "purple", f"**{latest['reproduced']} of {latest['bundles']}**"),
        Stat(boundaries, boundaries, "container boundaries hold, probed from inside",
             "amber", f"**{boundaries} of {boundaries}**"),
    )  # fmt: skip


def _wrap(text: str, size: int, room: float) -> list[str]:
    most = int(room // (size * WRAP_EM))
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > most:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    lines.append(line)
    return lines


def tiles(theme: Theme, stats: tuple[Stat, ...]) -> str:
    """The headline numbers as a row of tiles."""
    width, height, gap = 1280, 228, 16
    tile = (width - gap * (len(stats) - 1)) / len(stats)
    t = theme
    body = []
    for index, stat in enumerate(stats):
        x = index * (tile + gap)
        accent = getattr(t, stat.accent)
        body.append(
            f'<rect x="{x + 1:g}" y="1" width="{tile - 2:g}" height="{height - 2}" rx="16" '
            f'fill="{t.tile}" stroke="{t.border}" stroke-width="1.5"/>'
        )
        body.append(f'<rect x="{x + 26:g}" y="26" width="40" height="5" rx="2.5" fill="{accent}"/>')
        total = (
            ""
            if stat.total is None
            else f'<tspan fill="{t.muted}" font-size="30"> / {stat.total}</tspan>'
        )
        body.append(
            f'<text x="{x + 26:g}" y="96" font-family="{SANS}" font-size="56" font-weight="700" '
            f'fill="{accent}">{stat.value}{total}</text>'
        )
        for row, line in enumerate(_wrap(stat.caption, 19, tile - 52)):
            body.append(_text(x + 26, 140 + row * 26, line, size=19, fill=t.text))
    title = "; ".join(
        f"{stat.value}{'' if stat.total is None else f' of {stat.total}'} {stat.caption}"
        for stat in stats
    )
    return _svg(width, height, title, body)


def figures() -> dict[str, str]:
    """Every figure, by its file name under docs/assets."""
    stats = numbers()
    drawn = {}
    for theme in THEMES:
        drawn[f"arms-{theme.name}.svg"] = arms(theme)
        drawn[f"numbers-{theme.name}.svg"] = tiles(theme, stats)
        drawn[f"pipeline-{theme.name}.svg"] = pipeline(theme)
    return drawn


def main() -> int:
    for name, svg in figures().items():
        (ASSETS / name).write_text(svg, encoding="utf-8")
        print(f"wrote docs/assets/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
