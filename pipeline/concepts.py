"""The eligibility concept list: canonical things a criterion can be about, so criteria group across trials.

``config/concepts.yaml`` holds the entries; ``config/concept_variants.json`` maps every concept string the
extractor has produced to entry ids (a compound string such as "active HBV or HCV infection" maps to two).
The link step matches new strings against labels, synonyms and variants first, and sends only the rest to
the model, which picks an entry or proposes a new one (reviewed and promoted like tags).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from pipeline.models import CriterionTypeV2, Model

CONFIG = Path(__file__).parent / "config"
CONCEPTS_PATH = CONFIG / "concepts.yaml"
VARIANTS_PATH = CONFIG / "concept_variants.json"

ConceptType = CriterionTypeV2  # same list the v2 extraction uses


class Concept(Model):
    id: str
    label: str
    types: list[ConceptType] = Field(min_length=1, description="Criterion types it is used under, most typical first.")
    definition: str
    synonyms: list[str] = Field(default_factory=list)
    mesh_id: str | None = None
    codes: dict[str, str] = Field(
        default_factory=dict, description="Verified ids in standard vocabularies, e.g. {'atc': 'L01FF', 'ncit': 'C...'}."
    )
    status: Literal["active", "candidate", "deprecated"] = "active"


class ConceptList(Model):
    version: str
    concepts: list[Concept]

    def by_id(self) -> dict[str, Concept]:
        return {c.id: c for c in self.concepts}


def load_concepts(path: Path = CONCEPTS_PATH) -> ConceptList:
    return ConceptList.model_validate(yaml.safe_load(path.read_text()))


def load_variants(path: Path = VARIANTS_PATH) -> dict[str, list[str]]:
    return json.loads(path.read_text())


def key(text: str) -> str:
    """Matching key: lowercase, punctuation removed, a plural "s" dropped (on both sides, so it only has to agree)."""
    words = re.sub(r"[^\w\s]", " ", text.lower()).split()
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words)


def matcher(concepts: ConceptList, variants: dict[str, list[str]]) -> dict[str, list[str]]:
    """Matching key -> entry ids, from labels, ids, synonyms and seen variants (no model call)."""
    table: dict[str, list[str]] = {}
    for c in concepts.concepts:
        if c.status == "deprecated":
            continue
        for name in [c.id.replace("_", " "), c.label, *c.synonyms]:
            table.setdefault(key(name), [c.id])
    for text, ids in variants.items():
        table.setdefault(key(text), ids)
    return table


def link_exact(text: str, table: dict[str, list[str]]) -> list[str] | None:
    return table.get(key(text))
