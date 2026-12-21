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

from pipeline.models import Model

CONFIG = Path(__file__).parent / "config"
CONCEPTS_PATH = CONFIG / "concepts.yaml"
VARIANTS_PATH = CONFIG / "concept_variants.json"

# Criterion types, revised from run 1's fit issues (required_test, treatment_response, life_expectancy,
# administrative are new). The extraction schema switches to this list in its next version.
ConceptType = Literal[
    "age", "sex", "condition", "disease_stage", "treatment_response", "lab_threshold", "organ_function",
    "performance_status", "life_expectancy", "prior_therapy", "washout", "concurrent_medication", "comorbidity",
    "pregnancy", "consent", "required_test", "screening_instrument", "administrative", "other",
]


class Concept(Model):
    id: str
    label: str
    types: list[ConceptType] = Field(min_length=1, description="Criterion types it is used under, most typical first.")
    definition: str
    synonyms: list[str] = Field(default_factory=list)
    mesh_id: str | None = None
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
    """Matching key: lowercase, punctuation and extra spaces removed."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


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
