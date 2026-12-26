"""The command reference names every subcommand of the three programs, and nothing else."""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from orderwitness import cli
from orderwitness.curation import cli as curation_cli
from orderwitness.verifier import cli as verifier_cli

REFERENCE = Path(__file__).resolve().parents[2] / "docs" / "commands.md"

PROGRAMS: dict[str, Callable[[], argparse.ArgumentParser]] = {
    "ow": cli.build_parser,
    "ow-verifier": verifier_cli.build_parser,
    "ow-curate": curation_cli.build_parser,
}

ENTRY = re.compile(r"^(?:### |\| )`(ow(?:-verifier|-curate)?) ([a-z-]+)`", re.MULTILINE)
"""A command's own heading, or the first cell of a table row that describes it."""


def listed(build: Callable[[], argparse.ArgumentParser]) -> list[str]:
    """The names a program's parser accepts as its first argument, as --help lists them."""
    found = [
        action.choices
        for action in build()._actions
        if isinstance(action, argparse._SubParsersAction)
    ]
    assert len(found) == 1
    return list(found[0])


def subcommands(build: Callable[[], argparse.ArgumentParser]) -> set[str]:
    """The names a program's parser accepts as its first argument."""
    return set(listed(build))


def documented() -> dict[str, list[str]]:
    """Each program's subcommands as the reference gives them an entry, in the page's order."""
    entries: dict[str, list[str]] = {program: [] for program in PROGRAMS}
    for program, name in ENTRY.findall(REFERENCE.read_text(encoding="utf-8")):
        entries[program].append(name)
    return entries


@pytest.mark.parametrize("program", sorted(PROGRAMS))
def test_every_subcommand_has_one_entry_in_the_reference(program: str) -> None:
    names = documented()[program]
    real = subcommands(PROGRAMS[program])
    assert sorted(set(real) - set(names)) == [], "missing from docs/commands.md"
    assert sorted(set(names) - real) == [], "not a command any more"
    assert len(names) == len(set(names)), "a command has two entries"


@pytest.mark.parametrize("program", sorted(PROGRAMS))
def test_each_program_lists_its_commands_in_the_reference_s_order(program: str) -> None:
    assert listed(PROGRAMS[program]) == documented()[program], "reorder build_parser or the page"


def test_the_contents_link_every_command_section() -> None:
    text = REFERENCE.read_text(encoding="utf-8")
    contents = text.split("**Contents**", 1)[1].split("\n## ", 1)[0]
    sections = re.findall(r"^### `([^`]+)`", text, re.MULTILINE)
    linked = re.findall(r"\]\(#([a-z-]+)\)", contents)
    assert sections
    for section in sections:
        assert section.replace(" ", "-") in linked, section
