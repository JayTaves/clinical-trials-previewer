"""The tag taxonomy, plus a helper that lists seed candidates from the data."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from pipeline.models import Intervention, Model

TAXONOMY_PATH = Path(__file__).parent / "config" / "taxonomy.yaml"
TagType = Literal["setting", "treatment", "biomarker", "population", "scope", "design"]


class Tag(Model):
    id: str
    label: str
    type: TagType
    definition: str
    synonyms: list[str] = Field(default_factory=list)
    status: Literal["active", "candidate", "deprecated"] = "active"
    drugs: list[str] = Field(default_factory=list, description="Drug names that imply this tag when a study lists one.")


class Taxonomy(Model):
    version: str
    tags: list[Tag]

    def active(self) -> list[Tag]:
        return [t for t in self.tags if t.status == "active"]

    def by_id(self) -> dict[str, Tag]:
        return {t.id: t for t in self.tags}


def load_taxonomy(path: Path = TAXONOMY_PATH) -> Taxonomy:
    return Taxonomy.model_validate(yaml.safe_load(path.read_text()))


def _names_drug(text: str, drug: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(drug)}(?![\w-])", text, re.IGNORECASE) is not None


def implied_tags(interventions: list[Intervention], taxonomy: Taxonomy) -> list[tuple[str, str]]:
    """Active tags whose ``drugs`` a listed treatment names, as (tag id, the intervention name that names it)."""
    out = []
    for tag in taxonomy.active():
        for i in interventions:
            if any(_names_drug(text, d) for text in (i.name, *i.other_names) for d in tag.drugs):
                out.append((tag.id, i.name))
                break
    return out
