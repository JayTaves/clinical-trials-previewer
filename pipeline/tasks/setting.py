"""Task: who a study is for. Stage (limited or extensive) and line of treatment, each with an exact quote."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field

from pipeline.criteria import squash
from pipeline.llm import LlmRunner, TaskResult
from pipeline.models import FitIssue, Line, Model, SingleLine, Stage, Study
from pipeline.tasks.tagging import tagging_input

PROMPTS = Path(__file__).parent / "prompts"
SETTING_VERSION = "setting_v1"

STAGE_TAGS: dict[str, list[str]] = {"limited": ["limited_stage"], "extensive": ["extensive_stage"],
                                    "both": ["limited_stage", "extensive_stage"]}
LINE_TAGS: dict[str, str] = {"first_line": "first_line", "maintenance": "maintenance", "relapsed": "relapsed_refractory"}
SETTING_TAG_IDS = ("limited_stage", "extensive_stage", "first_line", "maintenance", "relapsed_refractory")


class SettingOut(Model):
    applies: Literal["treatment", "not_applicable"]
    applies_evidence: str | None = None
    stage: Stage
    stage_evidence: str | None = None
    line: Line
    lines: list[SingleLine] = Field(default_factory=list)
    line_evidence: str | None = None
    fit_issues: list[FitIssue] = Field(default_factory=list)


def setting_input(study: Study) -> str:
    return tagging_input(study)


def check_setting(out: SettingOut, input_text: str) -> list[str]:
    errors = []
    na = out.applies == "not_applicable"
    if na != (out.stage == "not_applicable") or na != (out.line == "not_applicable"):
        errors.append("applies, stage and line must all be not_applicable together, or none of them")
    if na and not out.applies_evidence:
        errors.append("applies is not_applicable, so applies_evidence must quote why")
    if out.stage not in ("not_stated", "not_applicable") and not out.stage_evidence:
        errors.append(f"stage is {out.stage}, so stage_evidence must quote the record")
    if out.line not in ("not_stated", "not_applicable") and not out.line_evidence:
        errors.append(f"line is {out.line}, so line_evidence must quote the record")
    if (out.line == "more_than_one") != (len(set(out.lines)) >= 2):
        errors.append("lines lists two or more lines exactly when line is more_than_one")
    haystack = squash(input_text)
    for field in ("applies_evidence", "stage_evidence", "line_evidence"):
        quote = getattr(out, field)
        if quote is not None and (not squash(quote) or squash(quote) not in haystack):
            errors.append(f"{field} is not an exact quote from the record: '{quote}'")
    return errors


def setting_flags(out: SettingOut) -> list[str]:
    return [f"{len(out.fit_issues)} fit issue(s) reported"] if out.fit_issues else []


def setting_tags(out: SettingOut) -> list[tuple[str, str]]:
    """The setting tags a result implies, each with its evidence: "both" gives both stage tags."""
    tags = [(t, out.stage_evidence or "") for t in STAGE_TAGS.get(out.stage, [])]
    lines = out.lines if out.line == "more_than_one" else [out.line]
    tags += [(LINE_TAGS[line], out.line_evidence or "") for line in lines if line in LINE_TAGS]
    return tags


def run_setting(runner: LlmRunner, study: Study) -> TaskResult:
    text = setting_input(study)
    return runner.run(
        task="setting",
        nct_id=study.nct_id,
        prompt_version=SETTING_VERSION,
        system=(PROMPTS / f"{SETTING_VERSION}.md").read_text(),
        user=text,
        schema=SettingOut,
        validate=lambda o: check_setting(o, text),
        flag=setting_flags,
        max_tokens=1500,
    )
