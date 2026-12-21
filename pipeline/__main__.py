"""Command-line entry point: ``python -m pipeline <command>``."""

from __future__ import annotations

import argparse
import importlib
import sys

# command -> (help text, module implementing it, or None if not built yet).
# A command module provides ``configure(parser)`` and ``run(args) -> int``.
COMMANDS: dict[str, tuple[str, str | None]] = {
    "fetch": ("Fetch the SCLC universe and cached study records from ClinicalTrials.gov", "pipeline.fetch"),
    "enrich": ("Run LLM enrichment (summary, eligibility, tags) on the sample", "pipeline.enrich"),
    "build": ("Write data/processed/ files and copy them into the web app", "pipeline.build"),
    "review": ("Write a review report for the latest enrichment run", "pipeline.review"),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m pipeline", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, (help_text, module) in COMMANDS.items():
        cmd = sub.add_parser(name, help=help_text, description=help_text)
        if module:
            importlib.import_module(module).configure(cmd)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _, module = COMMANDS[args.command]
    if module is None:
        print(f"'{args.command}' is not implemented yet", file=sys.stderr)
        return 2
    return importlib.import_module(module).run(args)


if __name__ == "__main__":
    sys.exit(main())
