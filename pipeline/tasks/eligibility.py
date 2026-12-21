"""Task: structure eligibility criteria into typed, quoted facts."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from pipeline.criteria import CriterionLine, clean_text, split_criteria
from pipeline.llm import LlmRunner, TaskResult
from pipeline.models import FitIssue, Model, Study

PROMPTS = Path(__file__).parent / "prompts"
ELIGIBILITY_VERSION = "eligibility_v1"
UNITS: set[str] = set(yaml.safe_load((Path(__file__).parents[1] / "config" / "units.yaml").read_text())["units"])

CriterionType = Literal[
    "age", "sex", "condition", "disease_stage", "lab_threshold", "organ_function", "performance_status",
    "prior_therapy", "washout", "concurrent_medication", "comorbidity", "pregnancy", "consent",
    "screening_instrument", "other",
]
Operator = Literal[">=", "<=", ">", "<", "=", "present", "absent"]
NUMERIC_OPERATORS = {">=", "<=", ">", "<", "="}


class Criterion(Model):
    line: int = Field(description="Number of the line this comes from.")
    section: Literal["inclusion", "exclusion"]
    type: CriterionType
    concept: str
    operator: Operator | None = None
    value: float | None = None
    unit: str | None = None
    time_window: str | None = None
    negated: bool = False
    source_text: str = Field(description="Exact words from the line, copied character for character.")


class EligibilityOut(Model):
    criteria: list[Criterion]
    fit_issues: list[FitIssue] = Field(default_factory=list)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", clean_text(text)).strip()


def _is_container(line: CriterionLine, lines: list[CriterionLine]) -> bool:
    return line.text.endswith(":") or any(other.parent == line.index for other in lines)


def check_eligibility(out: EligibilityOut, lines: list[CriterionLine], study: Study) -> list[str]:
    errors: list[str] = []
    by_index = {l.index: l for l in lines}
    covered: set[int] = set()
    for c in out.criteria:
        line = by_index.get(c.line)
        if line is None:
            errors.append(f"criterion '{c.source_text[:60]}' cites line {c.line}, which does not exist")
            continue
        covered.add(c.line)
        quote = _squash(c.source_text)
        if not quote or quote not in _squash(line.text):
            errors.append(f"source_text '{c.source_text}' is not an exact quote from line {c.line}: '{line.text}'")
        if line.section != "unsectioned" and c.section != line.section:
            errors.append(f"criterion from line {c.line} must have section '{line.section}', not '{c.section}'")
        if c.unit is not None and c.unit not in UNITS:
            errors.append(f"unit '{c.unit}' (line {c.line}) is not in the allowed list; use one of: {', '.join(sorted(UNITS))}")
        if c.operator in NUMERIC_OPERATORS and c.value is None:
            errors.append(f"criterion from line {c.line} has operator '{c.operator}' but no value")
        if c.value is not None and c.operator not in NUMERIC_OPERATORS:
            errors.append(f"criterion from line {c.line} has value {c.value} but no comparison operator")
    fit_text = " ".join(_squash(f.item) for f in out.fit_issues)
    for line in lines:
        if line.index in covered or _is_container(line, lines):
            continue
        if _squash(line.text) and _squash(line.text) in fit_text:
            continue
        errors.append(f"line {line.index} is not covered by any criterion or fit issue: '{line.text[:80]}'")
    return errors


def eligibility_flags(out: EligibilityOut, study: Study) -> list[str]:
    flags = []
    if out.fit_issues:
        flags.append(f"{len(out.fit_issues)} fit issue(s) reported")
    minimum = study.eligibility.minimum_age.years
    for c in out.criteria:
        if (c.type == "age" and c.section == "inclusion" and c.operator in (">=", ">") and c.unit == "years"
                and c.value is not None and minimum is not None and abs(c.value - minimum) > 0.01):
            flags.append(f"age criterion {c.operator} {c.value:g} years disagrees with registry minimumAge {minimum:g}")
    return flags


def eligibility_input(study: Study, lines: list[CriterionLine]) -> str:
    e = study.eligibility
    rows = []
    for l in lines:
        where = l.section if l.parent is None else f"{l.section}, under [{l.parent}]"
        rows.append(f"[{l.index}] ({where}) {l.text}")
    return "\n".join([
        f"Study: {study.nct_id}: {study.brief_title}",
        "Structured registry fields: "
        f"minimum age {e.minimum_age.raw or 'none'}; maximum age {e.maximum_age.raw or 'none'}; "
        f"sex {e.sex or 'not stated'}; healthy volunteers {e.healthy_volunteers}",
        "",
        "Criteria lines:",
        *rows,
    ])


def run_eligibility(runner: LlmRunner, study: Study) -> TaskResult | None:
    lines = split_criteria(study.eligibility.criteria_text)
    if not lines:
        return None
    return runner.run(
        task="eligibility",
        nct_id=study.nct_id,
        prompt_version=ELIGIBILITY_VERSION,
        system=(PROMPTS / f"{ELIGIBILITY_VERSION}.md").read_text(),
        user=eligibility_input(study, lines),
        schema=EligibilityOut,
        validate=lambda o: check_eligibility(o, lines, study),
        flag=lambda o: eligibility_flags(o, study),
        max_tokens=24000,
    )
