"""Task: assign tags from the closed taxonomy, with evidence; propose at most two new ones."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from pydantic import Field, create_model

from pipeline.llm import LlmRunner, TaskResult
from pipeline.models import FitIssue, Model, Study
from pipeline.tags import TagType, Taxonomy, load_taxonomy
from pipeline.tasks.summary import study_input

PROMPTS = Path(__file__).parent / "prompts"
TAGGING_VERSION = "tagging_v1"
MAX_TAGS = 14
MAX_PROPOSALS = 2
MAX_CRITERIA_CHARS = 5000


class ProposedTag(Model):
    label: str
    type: TagType
    parent_id: str | None = None
    evidence_text: str


def tagging_schema(taxonomy: Taxonomy) -> type[Model]:
    """Output schema whose tag_id is an enum of the taxonomy's active tags."""
    tag_ids = tuple(t.id for t in taxonomy.active())
    AssignedTag = create_model(  # noqa: N806
        "AssignedTag", __base__=Model,
        tag_id=(Literal[tag_ids], ...),  # type: ignore[valid-type]
        evidence_text=(str, ...),
    )
    return create_model(
        "TaggingOut", __base__=Model,
        tags=(list[AssignedTag], ...),  # type: ignore[valid-type]
        proposals=(list[ProposedTag], Field(default_factory=list)),
        fit_issues=(list[FitIssue], Field(default_factory=list)),
    )


def tagging_input(study: Study) -> str:
    criteria = study.eligibility.criteria_text or "(none)"
    if len(criteria) > MAX_CRITERIA_CHARS:
        criteria = criteria[:MAX_CRITERIA_CHARS] + " [truncated]"
    return f"{study_input(study)}\n\nEligibility criteria:\n{criteria}"


def taxonomy_prompt(taxonomy: Taxonomy) -> str:
    rows = [f"- {t.id} [{t.type}] {t.label}: {t.definition}" + (f" (also: {', '.join(t.synonyms)})" if t.synonyms else "")
            for t in taxonomy.active()]
    return f"Allowed tags (taxonomy version {taxonomy.version}):\n" + "\n".join(rows)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def check_tagging(out: Model, taxonomy: Taxonomy, input_text: str) -> list[str]:
    errors = []
    haystack = _squash(input_text)
    seen: set[str] = set()
    for t in out.tags:
        if t.tag_id in seen:
            errors.append(f"tag '{t.tag_id}' is assigned more than once")
        seen.add(t.tag_id)
        quote = _squash(t.evidence_text)
        if not quote or quote not in haystack:
            errors.append(f"evidence for '{t.tag_id}' is not an exact quote from the record: '{t.evidence_text}'")
    if len(out.tags) > MAX_TAGS:
        errors.append(f"{len(out.tags)} tags assigned; assign at most {MAX_TAGS}, only those that clearly apply")
    if len(out.proposals) > MAX_PROPOSALS:
        errors.append(f"{len(out.proposals)} proposals; propose at most {MAX_PROPOSALS}")
    names = {}
    for tag in taxonomy.tags:
        for name in [tag.id, tag.label, *tag.synonyms]:
            names[re.sub(r"[^a-z0-9]", "", name.lower())] = tag.id
    for p in out.proposals:
        existing = names.get(re.sub(r"[^a-z0-9]", "", p.label.lower()))
        if existing:
            errors.append(f"proposal '{p.label}' duplicates existing tag '{existing}'; assign that tag instead")
        quote = _squash(p.evidence_text)
        if not quote or quote not in haystack:
            errors.append(f"evidence for proposal '{p.label}' is not an exact quote from the record: '{p.evidence_text}'")
    return errors


def tagging_flags(out: Model) -> list[str]:
    flags = []
    if out.proposals:
        flags.append(f"{len(out.proposals)} new tag(s) proposed")
    if out.fit_issues:
        flags.append(f"{len(out.fit_issues)} fit issue(s) reported")
    return flags


def run_tagging(runner: LlmRunner, study: Study, taxonomy: Taxonomy | None = None) -> TaskResult:
    taxonomy = taxonomy or load_taxonomy()
    schema = tagging_schema(taxonomy)
    text = tagging_input(study)
    return runner.run(
        task="tagging",
        nct_id=study.nct_id,
        prompt_version=f"{TAGGING_VERSION}+taxonomy{taxonomy.version}",
        system=(PROMPTS / f"{TAGGING_VERSION}.md").read_text() + "\n\n" + taxonomy_prompt(taxonomy),
        user=text,
        schema=schema,
        validate=lambda o: check_tagging(o, taxonomy, text),
        flag=tagging_flags,
        max_tokens=6000,
    )
