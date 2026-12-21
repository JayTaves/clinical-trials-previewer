"""Command-line entry point: ``python -m pipeline <command>``."""

from __future__ import annotations

import argparse
import sys
from typing import Callable

# Each command registers a handler here as it is implemented.
COMMANDS: dict[str, tuple[str, Callable[[argparse.Namespace], int] | None]] = {
    "fetch": ("Fetch the SCLC universe and cached study records from ClinicalTrials.gov", None),
    "enrich": ("Run LLM enrichment (summary, eligibility, tags) on the sample", None),
    "build": ("Write data/processed/ files and copy them into the web app", None),
    "review": ("Write a review report for the latest enrichment run", None),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m pipeline", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, (help_text, _) in COMMANDS.items():
        sub.add_parser(name, help=help_text, description=help_text)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _, handler = COMMANDS[args.command]
    if handler is None:
        print(f"'{args.command}' is not implemented yet", file=sys.stderr)
        return 2
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
