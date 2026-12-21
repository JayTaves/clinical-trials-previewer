"""Pydantic models for normalized studies. They are the schema source of truth.

``export_schema`` writes the JSON Schema that the web app's TypeScript types are
generated from. Fields we compute (rather than copy from the registry) carry
``x-derived: true`` so the Data processing page can list them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MissingReason = Literal["not_applicable", "not_reported", "stale"]
Phase = Literal["EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3", "PHASE4", "NA"]
StudyType = Literal["INTERVENTIONAL", "OBSERVATIONAL", "EXPANDED_ACCESS"]
DateType = Literal["ACTUAL", "ESTIMATED"]


def derived(description: str, **kwargs: Any) -> Any:
    return Field(description=description, json_schema_extra={"x-derived": True}, **kwargs)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PhaseInfo(Model):
    phases: list[Phase] = Field(description="Phases as registered; combined phases list both, e.g. PHASE1 + PHASE2.")
    rank: int | None = derived(
        "Highest phase number (Early Phase 1 = 0, Phase 1 = 1, ... Phase 4 = 4); null when the study is not phased."
    )
    label: str = derived('Display label, e.g. "Phase 1/2", "Not phased", "Observational".')
    missing: MissingReason | None = derived("Why there is no phase, when there isn't one.")


class StatusInfo(Model):
    overall: str = Field(description="overallStatus as registered, e.g. RECRUITING, COMPLETED, UNKNOWN.")
    label: str = derived("Readable status label.")
    last_known: str | None = Field(None, description="lastKnownStatus, given when overall status is UNKNOWN.")
    why_stopped: str | None = Field(None, description="Free-text reason for terminated, suspended or withdrawn studies.")
    stale: bool = derived("True when the status is UNKNOWN: the sponsor has not verified the record in 2+ years.")


class FlexDate(Model):
    value: str = Field(description="Date as registered: YYYY, YYYY-MM or YYYY-MM-DD.")
    precision: Literal["day", "month", "year"] = derived("Precision of value.")
    type: DateType | None = Field(None, description="ACTUAL or ESTIMATED (anticipated); null if not stated.")


class StudyDates(Model):
    start: FlexDate | None = None
    primary_completion: FlexDate | None = None
    completion: FlexDate | None = None
    first_posted: FlexDate | None = None
    last_update_posted: FlexDate | None = None


class Enrollment(Model):
    count: int | None = None
    type: DateType | None = Field(None, description="ACTUAL enrollment, or ESTIMATED (target).")
    missing: MissingReason | None = derived("Set when no count is registered.")


class Age(Model):
    raw: str | None = Field(description='Age limit as registered, e.g. "18 Years"; null means no limit.')
    years: float | None = derived("The limit converted to years.")


class Eligibility(Model):
    criteria_text: str | None = Field(description="Eligibility criteria text, with Markdown escapes removed.")
    minimum_age: Age
    maximum_age: Age
    sex: Literal["ALL", "FEMALE", "MALE"] | None = None
    healthy_volunteers: bool | None = None
    std_ages: list[str] = Field(default_factory=list, description="CHILD, ADULT, OLDER_ADULT.")


class Sponsor(Model):
    name: str
    sponsor_class: str | None = Field(None, description="INDUSTRY, NIH, OTHER_GOV, OTHER, ...")


class MeshTerm(Model):
    id: str
    term: str


class Intervention(Model):
    type: str
    name: str
    other_names: list[str] = Field(default_factory=list)


class Arm(Model):
    label: str
    type: str | None = None
    intervention_names: list[str] = Field(default_factory=list)


class Design(Model):
    allocation: str | None = None
    intervention_model: str | None = None
    primary_purpose: str | None = None
    masking: str | None = None
    observational_model: str | None = None
    time_perspective: str | None = None
    patient_registry: bool | None = None


class Locations(Model):
    countries: list[str] = derived("Distinct site countries, sorted.")
    site_count: int = derived("Number of registered sites.")


class SecondaryId(Model):
    id: str
    type: str | None = None
    domain: str | None = None


class Study(Model):
    nct_id: str
    url: str = derived("Link to the official record on ClinicalTrials.gov.")
    brief_title: str
    official_title: str | None = None
    acronym: str | None = None
    study_type: StudyType
    phase: PhaseInfo
    status: StatusInfo
    dates: StudyDates
    enrollment: Enrollment
    lead_sponsor: Sponsor | None = None
    collaborators: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list, description="Conditions as written by the sponsor.")
    condition_mesh: list[MeshTerm] = Field(default_factory=list, description="MeSH terms mapped by ClinicalTrials.gov.")
    keywords: list[str] = Field(default_factory=list)
    interventions: list[Intervention] = Field(default_factory=list)
    intervention_mesh: list[MeshTerm] = Field(default_factory=list)
    arms: list[Arm] = Field(default_factory=list)
    design: Design
    eligibility: Eligibility
    locations: Locations
    brief_summary: str | None = None
    detailed_description: str | None = None
    secondary_ids: list[SecondaryId] = Field(default_factory=list, description="Other registry IDs, e.g. EudraCT.")
    has_results: bool = False


def export_schema(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(Study.model_json_schema(), indent=2, sort_keys=True) + "\n")


# --- LLM enrichment --------------------------------------------------------

ValidationStatus = Literal["passed", "flagged", "failed", "refused"]


class FitIssue(Model):
    item: str = Field(description="The text that didn't fit, quoted from the input.")
    issue: Literal["no_good_fit", "multiple_fit", "ambiguous", "missing_info"]
    note: str = Field(description="One sentence on why it didn't fit.")


class Provenance(Model):
    model: str = Field(description="Model that produced the output (the fallback model if one served it).")
    prompt_version: str
    input_hash: str = Field(description="sha256 of system prompt, user prompt, prompt version, model and schema.")
    generated_at: str
    validation_status: ValidationStatus
