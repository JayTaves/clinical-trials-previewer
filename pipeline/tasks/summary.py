"""Task: one plain-language question per study, checked by rules and by an LLM judge."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import Field

from pipeline.llm import LlmRunner, TaskResult
from pipeline.models import FitIssue, Model, Study, ValidationStatus

PROMPTS = Path(__file__).parent / "prompts"
SUMMARY_VERSION = "summary_v1"
JUDGE_VERSION = "judge_v1"
MAX_WORDS = 35
# Acronyms readers may know; anything else in capitals outside parentheses is flagged as jargon.
KNOWN_ACRONYMS = {"HIV", "COVID", "US", "UK", "EU", "DNA", "MRI", "CT", "PET"}
MAX_DESCRIPTION_CHARS = 6000

NEVER = ("proven", "proves", "cure", "cures", "breakthrough", "miracle", "guarantee", "guaranteed")
# Efficacy verbs that overclaim for studies not designed to test efficacy.
EFFICACY = ("improve", "improves", "improving", "effective", "effectively", "better outcomes")


class SummaryOut(Model):
    summary: str = Field(description="One plain-language question, at most 30 words.")
    fit_issues: list[FitIssue] = Field(default_factory=list)


class JudgeOut(Model):
    faithful: int = Field(description="1 to 5")
    overclaims: bool
    covers_population: bool
    covers_intervention: bool
    covers_design: bool
    notes: str


def _is_efficacy_design(study: Study) -> bool:
    title = f"{study.brief_title} {study.official_title or ''}".lower()
    if re.search(r"\b(pilot|feasibility)\b", title):
        return False
    if study.study_type != "INTERVENTIONAL":
        return False
    return study.phase.rank is not None and study.phase.rank >= 2


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+(?:-[a-z]+)*", text.lower())


def check_summary(out: SummaryOut, study: Study) -> list[str]:
    text = out.summary.strip()
    errors = []
    n = len(text.split())
    if n > MAX_WORDS:
        errors.append(f"summary has {n} words; use at most {MAX_WORDS - 5}")
    if not text.endswith("?"):
        errors.append("summary must be phrased as a question ending with '?'")
    if len(re.findall(r"[.!?](?:\s|$)", text)) > 1:
        errors.append("summary must be one sentence")
    words = set(_words(text))
    for w in NEVER:
        if w in words:
            errors.append(f"remove '{w}': it claims or implies a result")
    if not _is_efficacy_design(study):
        lowered = text.lower()
        for w in EFFICACY:
            if re.search(rf"\b{re.escape(w)}\b", lowered):
                errors.append(
                    f"remove '{w}': this {study.phase.label.lower()} study is not designed to show that a treatment works"
                )
    return errors


def summary_flags(out: SummaryOut) -> list[str]:
    flags = []
    outside_parens = re.sub(r"\([^)]*\)", " ", out.summary)
    jargon = sorted({t for t in re.findall(r"\b[A-Z][A-Z0-9-]*[A-Z0-9]\b", outside_parens) if t not in KNOWN_ACRONYMS})
    if jargon:
        flags.append(f"unexplained acronym or code: {', '.join(jargon)}")
    if out.fit_issues:
        flags.append(f"{len(out.fit_issues)} fit issue(s) reported")
    return flags


def judge_checks(out: JudgeOut) -> list[str]:
    return [] if 1 <= out.faithful <= 5 else ["faithful must be an integer from 1 to 5"]


def judge_flags(out: JudgeOut) -> list[str]:
    flags = []
    if out.faithful <= 3:
        flags.append(f"judge faithfulness {out.faithful}/5")
    if out.overclaims:
        flags.append("judge: overclaims")
    for name in ("covers_population", "covers_intervention", "covers_design"):
        if not getattr(out, name):
            flags.append(f"judge: missing {name.removeprefix('covers_')}")
    return flags


def combined_status(summary: ValidationStatus, judge: ValidationStatus | None) -> ValidationStatus:
    """A summary is only 'passed' if the judge also passed it; a judge problem means review."""
    if summary in ("failed", "refused"):
        return summary
    if judge is None or judge == "passed":
        return summary
    return "flagged"


def study_input(study: Study) -> str:
    def join(items: list[str]) -> str:
        return "; ".join(items) if items else "(none listed)"

    description = study.detailed_description or ""
    if len(description) > MAX_DESCRIPTION_CHARS:
        description = description[:MAX_DESCRIPTION_CHARS] + " [truncated]"
    d = study.design
    design = ", ".join(
        f"{k}: {v}" for k, v in [
            ("allocation", d.allocation), ("model", d.intervention_model or d.observational_model),
            ("primary purpose", d.primary_purpose), ("masking", d.masking), ("time perspective", d.time_perspective),
        ] if v
    )
    enrollment = (
        f"{study.enrollment.count} ({(study.enrollment.type or 'type not stated').lower()})"
        if study.enrollment.count is not None else "not reported"
    )
    return "\n".join([
        f"Study: {study.nct_id}",
        f"Title: {study.brief_title}",
        f"Official title: {study.official_title or '(none)'}",
        f"Study type: {study.study_type}; phase: {study.phase.label}; status: {study.status.label}",
        f"Design: {design or '(not stated)'}",
        f"Enrollment: {enrollment}",
        f"Conditions: {join(study.conditions)}",
        f"Condition MeSH terms: {join([m.term for m in study.condition_mesh])}",
        f"Interventions: {join([f'{i.type.lower()}: {i.name}' for i in study.interventions])}",
        f"Arms: {join([a.label for a in study.arms])}",
        f"Sponsor: {study.lead_sponsor.name if study.lead_sponsor else '(not stated)'}",
        "",
        "Brief summary:",
        study.brief_summary or "(none)",
        "",
        "Detailed description:",
        description or "(none)",
    ])


def run_summary(runner: LlmRunner, study: Study) -> tuple[TaskResult, TaskResult | None]:
    record = study_input(study)
    summary = runner.run(
        task="summary",
        nct_id=study.nct_id,
        prompt_version=SUMMARY_VERSION,
        system=(PROMPTS / f"{SUMMARY_VERSION}.md").read_text(),
        user=record,
        schema=SummaryOut,
        validate=lambda o: check_summary(o, study),
        flag=summary_flags,
        max_tokens=4000,
    )
    if summary.status not in ("passed", "flagged"):
        return summary, None  # a failed summary is never shown, so it is not worth judging
    judge = runner.run(
        task="judge",
        nct_id=study.nct_id,
        prompt_version=JUDGE_VERSION,
        system=(PROMPTS / f"{JUDGE_VERSION}.md").read_text(),
        user=f"{record}\n\n---\nSummary to check:\n{summary.output.summary}",
        schema=JudgeOut,
        validate=judge_checks,
        flag=judge_flags,
        max_tokens=4000,
    )
    return summary, judge
