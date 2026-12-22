"""Task: structure eligibility criteria into typed facts: one positive concept per criterion, an effect (required
or excluded), qualifiers, time windows, subgroups and either/or alternatives. Each criterion names its line rather
than quoting it (the build fills in the text), and a failed check re-sends only the lines it names.

The task, schema and prompt keep their "v3" names: they are part of each cached result's input hash, and renaming
them would re-bill every study. Results of the earlier formats are still read by the build (see models.CriterionV2).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml
from pydantic import Field

from pipeline.criteria import CriterionLine, split_criteria, squash
from pipeline.llm import LlmRunner, PartialRepair, TaskResult
from pipeline.models import NUMERIC_OPERATORS, CriterionV3, FitIssue, Model, NonCriterion, Study

PROMPTS = Path(__file__).parent / "prompts"
UNITS: set[str] = set(yaml.safe_load((Path(__file__).parents[1] / "config" / "units.yaml").read_text())["units"])
ELIGIBILITY_VERSION = "eligibility_v3"
# Bump when the checks change: results that passed older checks must not be reused. 2: joined concepts fail again.
ELIGIBILITY_CHECKS = 2
NEGATIVE_START = re.compile(r"^(no|not|non-?existent|without|absence of|lack of|free of)\b", re.I)
JOINED = re.compile(r"\s(or|and/or)\s|\s/\s", re.I)
LINE_REF = re.compile(r"\bline (\d+)\b")
GROUP_REF = re.compile(r"\bany_of_group (\d+)\b")


class EligibilityV3Out(Model):
    criteria: list[CriterionV3]
    non_criteria: list[NonCriterion] = Field(default_factory=list)
    fit_issues: list[FitIssue] = Field(default_factory=list)


def _is_container(line: CriterionLine, lines: list[CriterionLine]) -> bool:
    return line.text.endswith(":") or any(other.parent == line.index for other in lines)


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


def check_eligibility(out: EligibilityV3Out, lines: list[CriterionLine]) -> list[str]:
    errors: list[str] = []
    by_index = {l.index: l for l in lines}
    covered: set[int] = {n.line for n in out.non_criteria}
    groups: dict[int, list[CriterionV3]] = {}
    for n in out.non_criteria:
        if n.line not in by_index:
            errors.append(f"non_criteria cites line {n.line}, which does not exist")
    for c in out.criteria:
        line = by_index.get(c.line)
        if line is None:
            errors.append(f"criterion '{c.concept[:60]}' cites line {c.line}, which does not exist")
            continue
        covered.add(c.line)
        if line.section != "unsectioned" and c.section != line.section:
            errors.append(f"criterion from line {c.line} must have section '{line.section}', not '{c.section}'")
        if NEGATIVE_START.search(c.concept.strip()):
            errors.append(f"concept '{c.concept}' (line {c.line}) is phrased as an absence; name the thing and set effect 'excluded'")
        if JOINED.search(c.concept):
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
        if line.index not in covered and not _is_container(line, lines) and squash(line.text):
            errors.append(f"line {line.index} is in neither criteria nor non_criteria: '{line.text[:80]}'")
    return errors


def eligibility_flags(out: EligibilityV3Out, study: Study) -> list[str]:
    """Only things a reviewer should look at: real fit problems and disagreements with registry fields."""
    flags = [f"fit issue: {f.issue}: {f.item[:60]}" for f in out.fit_issues]
    minimum = study.eligibility.minimum_age.years
    for c in out.criteria:
        if (c.type == "age" and c.effect == "required" and c.operator in (">=", ">") and c.unit == "years"
                and c.value is not None and minimum is not None and abs(c.value - minimum) > 0.01):
            flags.append(f"age criterion {c.operator} {c.value:g} years disagrees with registry minimumAge {minimum:g}")
    return flags


def _failing_lines(out: EligibilityV3Out, errors: list[str]) -> set[int] | None:
    """The lines the errors are about, or None when an error names no line (then the whole answer is redone)."""
    failing: set[int] = set()
    for e in errors:
        groups = [int(g) for g in GROUP_REF.findall(e)]
        found = {int(n) for n in LINE_REF.findall(e)} | {c.line for c in out.criteria if c.any_of_group in groups}
        if not found:
            return None
        failing |= found
    # A line in an any_of group goes back with the rest of its group, or the merge would split the group.
    groups = {c.any_of_group for c in out.criteria if c.line in failing and c.any_of_group is not None}
    return failing | {c.line for c in out.criteria if c.any_of_group in groups}


def partial_repair(study: Study, lines: list[CriterionLine]):
    """A repair hook for LlmRunner.run: re-send only the failing lines, then splice the answer back in."""
    by_index = {l.index: l for l in lines}

    def hook(out: EligibilityV3Out, errors: list[str]) -> PartialRepair | None:
        failing = _failing_lines(out, errors)
        if failing is None or not failing <= set(by_index):
            return None
        subset = [by_index[i] for i in sorted(failing)]
        previous = {
            "criteria": [c.model_dump(mode="json") for c in out.criteria if c.line in failing],
            "non_criteria": [n.model_dump(mode="json") for n in out.non_criteria if n.line in failing],
        }
        prompt = (
            f"{eligibility_input(study, subset)}\n\n---\nThese are only some of the study's lines. Your previous answer "
            f"for them was:\n{json.dumps(previous, indent=2, ensure_ascii=False)}\n\nIt failed these checks:\n"
            + "\n".join(f"- {e}" for e in errors)
            + "\n\nReturn criteria, non_criteria and fit_issues for these lines only, corrected so every check passes."
        )

        def merge(new: EligibilityV3Out) -> EligibilityV3Out:
            used = {c.any_of_group for c in out.criteria if c.line not in failing and c.any_of_group is not None}
            offset = max(used, default=0)
            renumber = {g: offset + i + 1 for i, g in enumerate(sorted({c.any_of_group for c in new.criteria if c.any_of_group is not None}))}
            fresh = [c.model_copy(update={"any_of_group": renumber.get(c.any_of_group)}) if c.any_of_group is not None else c
                     for c in new.criteria]
            criteria = [c for c in out.criteria if c.line not in failing] + fresh
            criteria.sort(key=lambda c: c.line)
            non = sorted([n for n in out.non_criteria if n.line not in failing] + list(new.non_criteria), key=lambda n: n.line)
            return EligibilityV3Out(criteria=criteria, non_criteria=non, fit_issues=list({json.dumps(f.model_dump(), sort_keys=True): f for f in [*out.fit_issues, *new.fit_issues]}.values()))

        return PartialRepair(prompt=prompt, merge=merge)

    return hook


def run_eligibility(runner: LlmRunner, study: Study) -> TaskResult | None:
    lines = split_criteria(study.eligibility.criteria_text)
    if not lines:
        return None
    return runner.run(
        task="eligibility_v3",
        nct_id=study.nct_id,
        prompt_version=f"{ELIGIBILITY_VERSION}+checks{ELIGIBILITY_CHECKS}",
        system=(PROMPTS / f"{ELIGIBILITY_VERSION}.md").read_text(),
        user=eligibility_input(study, lines),
        schema=EligibilityV3Out,
        validate=lambda o: check_eligibility(o, lines),
        flag=lambda o: eligibility_flags(o, study),
        max_tokens=32000,
        repair=partial_repair(study, lines),
    )
