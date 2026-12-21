"""The tag taxonomy, plus a helper that lists seed candidates from the data."""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from pipeline.models import Model

TAXONOMY_PATH = Path(__file__).parent / "config" / "taxonomy.yaml"
TagType = Literal["setting", "treatment", "biomarker", "population", "scope", "design"]


class Tag(Model):
    id: str
    label: str
    type: TagType
    definition: str
    synonyms: list[str] = Field(default_factory=list)
    mesh_id: str | None = None
    status: Literal["active", "candidate", "deprecated"] = "active"


class Taxonomy(Model):
    version: str
    tags: list[Tag]

    def active(self) -> list[Tag]:
        return [t for t in self.tags if t.status == "active"]

    def by_id(self) -> dict[str, Tag]:
        return {t.id: t for t in self.tags}


def load_taxonomy(path: Path = TAXONOMY_PATH) -> Taxonomy:
    return Taxonomy.model_validate(yaml.safe_load(path.read_text()))


def seed_candidates(studies_dir: Path, n: int = 60) -> dict[str, list[tuple[str, int]]]:
    """Most common MeSH terms, keywords and intervention types across cached records."""
    from pipeline.normalize import normalize

    studies = [normalize(json.loads(f.read_text())) for f in sorted(studies_dir.glob("*.json"))]
    count = lambda items: collections.Counter(items).most_common(n)  # noqa: E731
    return {
        "condition_mesh": count(m.term for s in studies for m in s.condition_mesh),
        "intervention_mesh": count(m.term for s in studies for m in s.intervention_mesh),
        "intervention_type": count(i.type for s in studies for i in s.interventions),
        "keywords": count(k.lower() for s in studies for k in s.keywords),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Print tag seed candidates")
    parser.add_argument("command", choices=["seed"])
    parser.add_argument("--studies", type=Path, default=Path("data/raw/ctgov/studies"))
    args = parser.parse_args()
    for group, items in seed_candidates(args.studies).items():
        print(f"## {group}")
        print("\n".join(f"{c:4d}  {term}" for term, c in items))
        print()
