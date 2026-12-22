"""Command-line entry point: ``python -m pipeline <command>``."""

from __future__ import annotations

import argparse
import importlib
import sys

# command -> (help text, module implementing it). A command module provides ``configure(parser)`` and ``run(args) -> int``.
COMMANDS: dict[str, tuple[str, str]] = {
    "fetch": ("Fetch the SCLC universe and cached study records from ClinicalTrials.gov", "pipeline.fetch"),
    "conditions": ("Count every registered trial in the MeSH condition tree", "pipeline.conditions"),
    "enrich": ("Run LLM enrichment (summary, eligibility, tags) on the sample", "pipeline.enrich"),
    "build": ("Write data/processed/ files and copy them into the web app", "pipeline.build"),
    "review": ("Write a review report for the latest enrichment run", "pipeline.review"),
    "drugs": ("Look up the sample's drugs in RxNorm and the NCI Thesaurus, into drug_codes.json", "pipeline.drugs"),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m pipeline", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, (help_text, module) in COMMANDS.items():
        importlib.import_module(module).configure(sub.add_parser(name, help=help_text, description=help_text))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return importlib.import_module(COMMANDS[args.command][1]).run(args)


if __name__ == "__main__":
    sys.exit(main())
