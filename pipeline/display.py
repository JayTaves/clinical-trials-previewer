"""Turn either extraction version into the criteria the site shows, linked to the concept list.

v1 said "no" three ways and inconsistently; the mapping below reads its exclusion section as "excluded", and an
inclusion criterion as "excluded" only when it is negated or requires absence. v2 states the effect directly.
Linking here is the free part of the link step (labels, synonyms, seen variants, drug ATC classes): unmatched
concepts keep no ids until the model-backed link call runs with the paid re-extraction.
"""

from __future__ import annotations

from pipeline.concepts import ConceptList
from pipeline.drugs import DrugCodes
from pipeline.link import link_exact
from pipeline.models import Criterion, CriterionV2, DisplayCriterion


def from_v1(c: Criterion) -> DisplayCriterion:
    excluded = c.section == "exclusion" or c.negated or c.operator == "absent"
    numeric = c.operator if c.operator not in (None, "present", "absent") else None
    return DisplayCriterion(
        line=c.line, section=c.section, effect="excluded" if excluded else "required", type=c.type, concept=c.concept,
        operator=numeric, value=c.value if numeric else None, unit=c.unit if numeric else None,
        time_window=c.time_window, source_text=c.source_text,
    )


def from_v2(c: CriterionV2) -> DisplayCriterion:
    return DisplayCriterion(
        line=c.line, section=c.section, effect=c.effect, type=c.type, concept=c.concept, qualifiers=list(c.qualifiers),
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
