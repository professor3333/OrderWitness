"""Command-line entry point for the ``ow`` tool."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from orderwitness import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ow",
        description=(
            "Explain an order-dependent pytest failure: find the earlier test that "
            "changed shared state and verify the mechanism with controlled replays."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
