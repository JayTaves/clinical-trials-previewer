"""Task: eligibility criteria v3. The same structure as v2, but each criterion names its line instead of quoting it,
which shortens the answer by about a quarter, and a failed check re-sends only the lines it names."""

from __future__ import annotations

import json
import re

from pydantic import Field

from pipeline.criteria import CriterionLine, split_criteria
from pipeline.llm import LlmRunner, PartialRepair, TaskResult
from pipeline.models import CriterionV3, FitIssue, Model, NonCriterion, Study
from pipeline.tasks.eligibility import PROMPTS, eligibility_input
from pipeline.tasks.eligibility_v2 import check_eligibility_v2, eligibility_v2_flags

ELIGIBILITY_V3_VERSION = "eligibility_v3"
# Bump when the checks change: results that passed older checks must not be reused. 2: joined concepts fail again.
ELIGIBILITY_V3_CHECKS = 2
LINE_REF = re.compile(r"\bline (\d+)\b")
GROUP_REF = re.compile(r"\bany_of_group (\d+)\b")


class EligibilityV3Out(Model):
    criteria: list[CriterionV3]
    non_criteria: list[NonCriterion] = Field(default_factory=list)
    fit_issues: list[FitIssue] = Field(default_factory=list)


def check_eligibility_v3(out: EligibilityV3Out, lines: list[CriterionLine]) -> list[str]:
    # Joined concepts ("X or Y") fail: as a flag only, the model lumped lists into one concept that groups with
    # nothing in other studies. The repair re-sends just the offending lines, so enforcing it is cheap.
    return check_eligibility_v2(out, lines, quotes=False)  # type: ignore[arg-type]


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


def partial_repair_v3(study: Study, lines: list[CriterionLine]):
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


def run_eligibility_v3(runner: LlmRunner, study: Study) -> TaskResult | None:
    lines = split_criteria(study.eligibility.criteria_text)
    if not lines:
        return None
    return runner.run(
        task="eligibility_v3",
        nct_id=study.nct_id,
        prompt_version=f"{ELIGIBILITY_V3_VERSION}+checks{ELIGIBILITY_V3_CHECKS}",
        system=(PROMPTS / f"{ELIGIBILITY_V3_VERSION}.md").read_text(),
        user=eligibility_input(study, lines),
        schema=EligibilityV3Out,
        validate=lambda o: check_eligibility_v3(o, lines),
        flag=lambda o: eligibility_v2_flags(o, study),  # type: ignore[arg-type]
        max_tokens=32000,
        repair=partial_repair_v3(study, lines),
    )
