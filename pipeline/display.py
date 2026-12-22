"""Turn extracted criteria into the ones the site shows, linked to the concept list and merged where repeated.

Linking here is free matching only (labels, synonyms, seen variants, drug ATC classes); a concept that matches none
keeps no ids. ``pipeline.link`` also has a model-backed step for those, not yet run.
"""

from __future__ import annotations

from typing import NamedTuple

from pipeline.concepts import ConceptList, load_concepts, load_variants
from pipeline.drugs import DrugCodes, load_drug_codes, norm
from pipeline.link import link_exact
from pipeline.models import CriterionV2, DisplayCriterion


class Vocab(NamedTuple):
    """What criteria are linked against: the concept list, every spelling seen before, and drug codes."""
    concepts: ConceptList
    variants: dict[str, list[str]]
    drugs: dict[str, DrugCodes]

    @classmethod
    def load(cls) -> Vocab:
        return cls(load_concepts(), load_variants(), load_drug_codes())


def from_v2(c: CriterionV2) -> DisplayCriterion:
    return DisplayCriterion(
        lines=[c.line], section=c.section, effect=c.effect, type=c.type, concept=c.concept, qualifiers=list(c.qualifiers),
        operator=c.operator, value=c.value, unit=c.unit, time_window=c.time_window.text if c.time_window else None,
        applies_to=c.applies_to, any_of_group=c.any_of_group, drugs=list(c.drugs), source_text=c.source_text,
    )


def link_all(criteria: list[DisplayCriterion], concepts: ConceptList, variants: dict[str, list[str]],
             drugs: dict[str, DrugCodes]) -> list[DisplayCriterion]:
    linked, _ = link_exact([c.concept for c in criteria] + [d for c in criteria for d in c.drugs], concepts, variants, drugs)
    for c in criteria:
        ids = list(linked[c.concept].ids) if c.concept in linked else []
        for d in c.drugs:  # a named drug adds its class
            ids += [i for i in (linked[d].ids if d in linked else []) if i not in ids]
        c.concept_ids = ids
    return criteria


def _key(c: DisplayCriterion) -> tuple:
    concept = tuple(sorted(c.concept_ids)) or norm(c.concept)
    return (c.effect, c.type, concept, c.operator, c.value, c.unit, c.time_window, c.applies_to, tuple(sorted(c.qualifiers)))


def merge_duplicates(criteria: list[DisplayCriterion], cohort_of: dict[int, str]) -> list[DisplayCriterion]:
    """Merge criteria that say the same thing (platform trials repeat their criteria under each cohort's heading).

    Either/or groups merge only as whole units with identical members; the first group's number is kept. Each merged
    criterion keeps every source line, and ``cohorts`` lists the cohorts those lines fall under.
    """
    units: list[list[DisplayCriterion]] = []
    groups: dict[int, list[DisplayCriterion]] = {}
    for c in criteria:
        if c.any_of_group is None:
            units.append([c])
        elif c.any_of_group in groups:
            groups[c.any_of_group].append(c)
        else:
            groups[c.any_of_group] = [c]
            units.append(groups[c.any_of_group])

    merged: dict[tuple, list[DisplayCriterion]] = {}
    out: list[list[DisplayCriterion]] = []
    for unit in units:
        key = tuple(sorted((_key(c) for c in unit), key=repr))
        if key not in merged:
            merged[key] = [c.model_copy(deep=True) for c in unit]
            out.append(merged[key])
            continue
        first = sorted(merged[key], key=lambda c: repr(_key(c)))
        for kept, dup in zip(first, sorted(unit, key=lambda c: repr(_key(c)))):
            kept.lines = sorted(set(kept.lines) | set(dup.lines))

    result = [c for unit in out for c in unit]
    for c in result:
        c.cohorts = list(dict.fromkeys(cohort_of[l] for l in c.lines if l in cohort_of))
    return result
