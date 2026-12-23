"""Render a recorded demo run as an animated terminal SVG for the README.

usage: python docs/assets/render_demo.py CAST_JSON OUT_SVG

The cast is what record_demo.py wrote: each command, its exit status, how long it took and the
lines it printed. The SVG shows one scene per command. The command is typed, a short wait
stands for its real duration, which is printed, and then its output appears. Lines wider than
the terminal are cut with an ellipsis. Only opacity and transform are animated, so the file
plays where an SVG is shown as an image.
"""

from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path
from typing import Any

TITLE = "parse_it, a real run recorded on 2026-12-23: waits shortened, long lines cut"
COLUMNS, ROWS = 100, 25
CHAR_W, LINE_H, FONT = 8.4, 18, 14
PAD_X, TOP = 16, 44
WIDTH = round(PAD_X * 2 + COLUMNS * CHAR_W)
HEIGHT = TOP + ROWS * LINE_H + 14
TYPE_S = 1.1
"""Seconds to type one line of a command."""
HOLD_MIN_S, HOLD_LINE_S, HOLD_MAX_S = 2.2, 0.22, 7.0
"""How long a command's output stays: a base, more for each line, and a ceiling."""
END_S = 3.0
BACKGROUND, BAR, TEXT, DIM, PROMPT, GOOD = (
    "#0d1117",
    "#161b22",
    "#c9d1d9",
    "#8b949e",
    "#3fb950",
    "#56d364",
)
GOOD_MARKS = ("MECHANISM SUPPORTED", "REPRODUCED", "3/3", "mechanism_supported")
STEP_NUMBERS = tuple(f"{n}." for n in range(1, 25))
FONTS = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"


def wait_s(real: float) -> float:
    """The wait shown for a command that really took ``real`` seconds."""
    return min(max(real, 0.3), 1.8)


def wrap_command(command: str) -> list[str]:
    """The command as typed, split at words into shell continuation lines that fit."""
    lines, line = [], "$"
    for word in command.split(" "):
        if len(line) + 1 + len(word) > COLUMNS - 2:
            lines.append(line + " \\")
            line = "   "
        line += " " + word
    lines.append(line)
    return lines


def cut(line: str) -> str:
    return line if len(line) <= COLUMNS else line[: COLUMNS - 1] + "…"


def _visible(name: str, total: float, on: float, off: float) -> str:
    a, b, eps = 100 * on / total, 100 * off / total, 0.001
    return (
        f"@keyframes {name}{{0%{{opacity:0}}{a:.3f}%{{opacity:0}}{a + eps:.3f}%{{opacity:1}}"
        f"{b:.3f}%{{opacity:1}}{b + eps:.3f}%{{opacity:0}}100%{{opacity:0}}}}"
        f".{name}{{animation:{name} {total:.2f}s linear infinite}}"
    )


def _typing(name: str, total: float, start: float, width: float) -> str:
    a, b = 100 * start / total, 100 * (start + TYPE_S) / total
    moved = f"transform:translateX({width:.1f}px)"
    return (
        f"@keyframes {name}{{0%{{transform:translateX(0)}}{a:.3f}%{{transform:translateX(0)}}"
        f"{b:.3f}%{{{moved}}}100%{{{moved}}}}}"
        f".{name}{{animation:{name} {total:.2f}s linear infinite}}"
    )


def _text(x: float, row: int, content: str, color: str, *, bold: bool = False) -> str:
    weight = ' font-weight="600"' if bold else ""
    y = TOP + row * LINE_H + FONT
    return (
        f'<text x="{x:.1f}" y="{y}" fill="{color}"{weight} xml:space="preserve">'
        f"{escape(content)}</text>"
    )


def _good(line: str) -> bool:
    return any(mark in line for mark in GOOD_MARKS) and not line.lstrip().startswith(STEP_NUMBERS)


def render(cast: list[dict[str, Any]], title: str = TITLE) -> str:
    """The animated SVG of ``cast``."""
    timeline, clock = [], 0.0
    for step in cast:
        command = wrap_command(step["command"])
        output = [cut(line) for _, line in step["lines"]]
        typed = clock + TYPE_S * len(command)
        shown = typed + wait_s(step["seconds"])
        end = shown + min(HOLD_MAX_S, HOLD_MIN_S + HOLD_LINE_S * len(output))
        timeline.append((clock, typed, shown, end, command, output, step["seconds"]))
        clock = end
    total = clock + END_S
    styles, scenes = [], []
    for index, (start, typed, shown, end, command, output, seconds) in enumerate(timeline):
        if index == len(timeline) - 1:
            end = total - 0.01
        styles += [
            _visible(f"s{index}", total, start, end),
            _visible(f"w{index}", total, typed, shown),
            _visible(f"o{index}", total, shown, end),
        ]
        parts = [f'<g class="s{index}" opacity="0">']
        for row, line in enumerate(command):
            name, width = f"t{index}_{row}", (len(line) + 1) * CHAR_W
            styles.append(_typing(name, total, start + TYPE_S * row, width))
            if line.startswith("$"):
                parts.append(_text(PAD_X, row, "$", PROMPT, bold=True))
                parts.append(_text(PAD_X + 2 * CHAR_W, row, line[2:], TEXT))
            else:
                parts.append(_text(PAD_X, row, line, TEXT))
            parts.append(
                f'<rect class="{name}" x="{PAD_X - 2}" y="{TOP + row * LINE_H}" '
                f'width="{width + 4:.1f}" height="{LINE_H}" fill="{BACKGROUND}"/>'
            )
        below = len(command)
        parts.append(f'<g class="w{index}" opacity="0">')
        parts.append(_text(PAD_X, below, f"  running… (it took {seconds:.1f} s)", DIM))
        parts.append(f'</g><g class="o{index}" opacity="0">')
        for row, line in enumerate(output):
            good = _good(line)
            parts.append(_text(PAD_X, below + row, line, GOOD if good else TEXT, bold=good))
        parts.append(_text(PAD_X, below + len(output), f"  # took {seconds:.1f} s", DIM))
        parts.append("</g></g>")
        scenes.append("".join(parts))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{escape(title)}">'
        f"<title>{escape(title)}</title>"
        f"<style>text{{font-family:{FONTS};font-size:{FONT}px}}{''.join(styles)}</style>"
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="8" fill="{BACKGROUND}"/>'
        f'<rect width="{WIDTH}" height="30" rx="8" fill="{BAR}"/>'
        f'<rect y="22" width="{WIDTH}" height="8" fill="{BAR}"/>'
        '<circle cx="18" cy="15" r="5" fill="#ff5f56"/>'
        '<circle cx="34" cy="15" r="5" fill="#ffbd2e"/>'
        '<circle cx="50" cy="15" r="5" fill="#27c93f"/>'
        f'<text x="{WIDTH / 2:.0f}" y="19" fill="{DIM}" text-anchor="middle" font-size="12">'
        f"{escape(title)}</text>" + "".join(scenes) + "</svg>\n"
    )


def main(argv: list[str]) -> int:
    cast = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    Path(argv[2]).write_text(render(cast), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
