"""Link step: each extracted criterion's concept text -> concept-list ids.

Code matching (labels, synonyms, every variant seen before) handles most strings for free. The rest go to
the model in one small call per run, with the concept list: it picks ids or proposes a new entry. Accepted
picks are written back to concept_variants.json, so the same string never costs a call again; proposals
are reviewed and promoted like tag proposals. Changing the list re-runs only this step, never extraction.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from pipeline.concepts import ConceptList, ConceptType, key, matcher
from pipeline.drugs import DrugCodes
from pipeline.models import Model

LINK_VERSION = "link_v1"


class ProposedConcept(Model):
    id: str = Field(description="snake_case")
    label: str
    type: ConceptType
    definition: str


class LinkDecision(Model):
    text: str = Field(description="The concept text exactly as given.")
    ids: list[str] = Field(default_factory=list, description="Existing concept ids that name this thing.")
    proposal: ProposedConcept | None = Field(default=None, description="Only when no existing id fits.")


class LinkOut(Model):
    decisions: list[LinkDecision]


class Link(Model):
    text: str
    ids: list[str]
    source: Literal["exact", "drug_class", "model", "proposal", "unlinked"]


def link_exact(
    texts: list[str], concepts: ConceptList, variants: dict[str, list[str]], drugs: dict[str, DrugCodes] | None = None
) -> tuple[dict[str, Link], list[str]]:
    """Free matching: names and variants first, then a single drug -> its ATC class -> the class entry."""
    table = matcher(concepts, variants)
    by_atc = {c.codes["atc"]: c.id for c in concepts.concepts if "atc" in c.codes}
    linked, pending = {}, []
    for t in dict.fromkeys(texts):
        ids = table.get(key(t))
        drug = (drugs or {}).get(t.strip().lower())
        atc_ids = [by_atc[a] for a in (drug.atc if drug else []) if a in by_atc]
        if ids:
            linked[t] = Link(text=t, ids=ids, source="exact")
        elif atc_ids:
            linked[t] = Link(text=t, ids=list(dict.fromkeys(atc_ids)), source="drug_class")
        else:
            pending.append(t)
    return linked, pending


def link_prompt(concepts: ConceptList) -> str:
    rows = [f"{c.id} | {c.label} | {', '.join(c.synonyms[:4])}" for c in concepts.concepts if c.status == "active"]
    return (
        "You map eligibility-criterion concept names from clinical trials onto a fixed concept list so criteria "
        "group across trials. For each name, give the ids that name the same thing, ignoring qualifiers such as "
        "treated, active, prior or severity. Use several ids only if the name covers several things. If nothing "
        "fits, give no ids and propose a new entry. Concept list (id | label | synonyms):\n" + "\n".join(rows)
    )


def check_link(out: LinkOut, pending: list[str], concepts: ConceptList) -> list[str]:
    ids = set(concepts.by_id())
    errors = []
    got = {d.text for d in out.decisions}
    errors += [f"no decision for '{t}'" for t in pending if t not in got]
    for d in out.decisions:
        if d.text not in pending:
            errors.append(f"'{d.text}' was not in the list to link")
        unknown = [i for i in d.ids if i not in ids]
        if unknown:
            errors.append(f"'{d.text}': unknown ids {unknown}; use ids from the list or propose")
        if not d.ids and d.proposal is None:
            errors.append(f"'{d.text}': give ids or a proposal")
        if d.proposal is not None and d.proposal.id in ids:
            errors.append(f"'{d.text}': proposal id '{d.proposal.id}' already exists; use it")
    return errors


def apply_decisions(out: LinkOut, variants: dict[str, list[str]]) -> dict[str, Link]:
    """Accepted picks become variants (no call next time). Proposals stay unlinked until promoted."""
    links = {}
    for d in out.decisions:
        if d.ids:
            variants[d.text] = list(d.ids)
            links[d.text] = Link(text=d.text, ids=list(d.ids), source="model")
        else:
            links[d.text] = Link(text=d.text, ids=[], source="proposal")
    return links


def standardization(links: dict[str, Link], criteria_texts: list[str]) -> dict[str, float]:
    """The numbers that show the vocabulary converging: linked share, ids per criterion, proposals."""
    n = len(criteria_texts) or 1
    linked = [t for t in criteria_texts if links.get(t) and links[t].ids]
    distinct = {i for t in linked for i in links[t].ids}
    return {
        "criteria": len(criteria_texts),
        "linked_share": round(len(linked) / n, 3),
        "exact_share": round(sum(1 for t in criteria_texts if links.get(t) and links[t].source == "exact") / n, 3),
        "distinct_concepts_per_criterion": round(len(distinct) / n, 3),
        "proposals": sum(1 for l in links.values() if l.source == "proposal"),
    }
