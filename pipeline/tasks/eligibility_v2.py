"""Task: eligibility criteria v2 (one positive concept per criterion, one effect field, structured qualifiers,
time windows, subgroups and alternatives). Runs beside v1 until the re-extraction; see models.CriterionV2."""

from __future__ import annotations

import re

from pydantic import Field

from pipeline.criteria import CriterionLine, split_criteria
from pipeline.llm import LlmRunner, TaskResult
from pipeline.models import NUMERIC_OPERATORS, CriterionV2, FitIssue, Model, NonCriterion, Study
from pipeline.tasks.eligibility import PROMPTS, UNITS, _is_container, _squash, eligibility_input

ELIGIBILITY_V2_VERSION = "eligibility_v2"
NEGATIVE_START = re.compile(r"^(no|not|non-?existent|without|absence of|lack of|free of)\b", re.I)
JOINED = re.compile(r"\s(or|and/or)\s|\s/\s", re.I)


class EligibilityV2Out(Model):
    criteria: list[CriterionV2]
    non_criteria: list[NonCriterion] = Field(default_factory=list)
    fit_issues: list[FitIssue] = Field(default_factory=list)


def check_eligibility_v2(out: EligibilityV2Out, lines: list[CriterionLine], quotes: bool = True,
                         joined_is_error: bool = True) -> list[str]:
    errors: list[str] = []
    by_index = {l.index: l for l in lines}
    covered: set[int] = {n.line for n in out.non_criteria}
    groups: dict[int, list[CriterionV2]] = {}
    for n in out.non_criteria:
        if n.line not in by_index:
            errors.append(f"non_criteria cites line {n.line}, which does not exist")
    for c in out.criteria:
        line = by_index.get(c.line)
        if line is None:
            errors.append(f"criterion '{c.concept[:60]}' cites line {c.line}, which does not exist")
            continue
        covered.add(c.line)
        if quotes and (not _squash(c.source_text) or _squash(c.source_text) not in _squash(line.text)):
            errors.append(f"source_text '{c.source_text}' is not an exact quote from line {c.line}: '{line.text}'")
        if line.section != "unsectioned" and c.section != line.section:
            errors.append(f"criterion from line {c.line} must have section '{line.section}', not '{c.section}'")
        if NEGATIVE_START.search(c.concept.strip()):
            errors.append(f"concept '{c.concept}' (line {c.line}) is phrased as an absence; name the thing and set effect 'excluded'")
        if joined_is_error and JOINED.search(c.concept):
            errors.append(f"concept '{c.concept}' (line {c.line}) joins several things; make one criterion per thing")
        if c.unit is not None and c.unit not in UNITS:
            errors.append(f"unit '{c.unit}' (line {c.line}) is not in the allowed list; use one of: {', '.join(sorted(UNITS))}")
        if c.operator in NUMERIC_OPERATORS and c.value is None:
            errors.append(f"criterion from line {c.line} has operator '{c.operator}' but no value")
        if c.value is not None and c.operator is None:
            errors.append(f"criterion from line {c.line} has value {c.value:g} but no operator")
        if c.any_of_group is not None:
            groups.setdefault(c.any_of_group, []).append(c)
    for g, members in groups.items():
        if len(members) < 2:
            errors.append(f"any_of_group {g} has only one criterion; alternatives need at least two")
        elif len({m.effect for m in members}) > 1:
            errors.append(f"any_of_group {g} mixes required and excluded criteria")
    for line in lines:
        if line.index not in covered and not _is_container(line, lines) and _squash(line.text):
            errors.append(f"line {line.index} is in neither criteria nor non_criteria: '{line.text[:80]}'")
    return errors


def eligibility_v2_flags(out: EligibilityV2Out, study: Study) -> list[str]:
    """Only things a reviewer should look at: real fit problems and disagreements with registry fields."""
    flags = [f"fit issue: {f.issue}: {f.item[:60]}" for f in out.fit_issues]
    minimum = study.eligibility.minimum_age.years
    for c in out.criteria:
        if (c.type == "age" and c.effect == "required" and c.operator in (">=", ">") and c.unit == "years"
                and c.value is not None and minimum is not None and abs(c.value - minimum) > 0.01):
            flags.append(f"age criterion {c.operator} {c.value:g} years disagrees with registry minimumAge {minimum:g}")
    return flags


def run_eligibility_v2(runner: LlmRunner, study: Study) -> TaskResult | None:
    lines = split_criteria(study.eligibility.criteria_text)
    if not lines:
        return None
    return runner.run(
        task="eligibility_v2",
        nct_id=study.nct_id,
        prompt_version=ELIGIBILITY_V2_VERSION,
        system=(PROMPTS / f"{ELIGIBILITY_V2_VERSION}.md").read_text(),
        user=eligibility_input(study, lines),
        schema=EligibilityV2Out,
        validate=lambda o: check_eligibility_v2(o, lines),
        flag=lambda o: eligibility_v2_flags(o, study),
        max_tokens=32000,
    )
