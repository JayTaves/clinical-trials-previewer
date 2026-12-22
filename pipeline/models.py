"""Pydantic models: normalized studies, LLM task outputs, and the files the site reads. The schema source of truth.

``export_schemas`` writes the JSON Schema that the web app's TypeScript types are generated from. Fields we
compute (rather than copy from the registry) carry ``x-derived: true`` so the Data processing page can list them.
``Study`` mirrors the registry record a little more fully than the site shows (e.g. results flag, posting dates),
so the data files stay useful beyond today's pages.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

MissingReason = Literal["not_applicable", "not_reported", "stale"]
Phase = Literal["EARLY_PHASE1", "PHASE1", "PHASE2", "PHASE3", "PHASE4", "NA"]
StudyType = Literal["INTERVENTIONAL", "OBSERVATIONAL", "EXPANDED_ACCESS"]
DateType = Literal["ACTUAL", "ESTIMATED"]


def derived(description: str, **kwargs: Any) -> Any:
    return Field(description=description, json_schema_extra={"x-derived": True}, **kwargs)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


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
    group: str = derived(
        "Status family for charts and filters: Not yet recruiting, Recruiting, Active, not recruiting, "
        "Completed, Stopped early, Unknown status, Expanded access."
    )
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
    intervention_mesh_ancestors: list[MeshTerm] = Field(default_factory=list, description="Broader MeSH terms above the intervention terms, e.g. Platinum Compounds.")
    arms: list[Arm] = Field(default_factory=list)
    design: Design
    eligibility: Eligibility
    locations: Locations
    brief_summary: str | None = None
    detailed_description: str | None = None
    secondary_ids: list[SecondaryId] = Field(default_factory=list, description="Other registry IDs, e.g. EudraCT.")
    has_results: bool = False


# --- LLM enrichment --------------------------------------------------------

DrugClass = Literal["platinum", "other_chemo", "checkpoint", "dll3", "other_targeted", "radiation", "other_drug", "none"]

Stage = Literal["limited", "extensive", "both", "not_stated", "not_applicable"]
Line = Literal["first_line", "maintenance", "relapsed", "more_than_one", "not_stated", "not_applicable"]
SingleLine = Literal["first_line", "maintenance", "relapsed"]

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


# --- structured eligibility ----------------------------------------------------------
# One positive concept per criterion, one effect field, qualifiers and time windows as structure, and
# non-criteria lines listed apart from real fit problems. Concept ids are added afterwards by the link step.

CriterionTypeV2 = Literal[
    "age", "sex", "condition", "disease_stage", "treatment_response", "lab_threshold", "organ_function",
    "performance_status", "life_expectancy", "prior_therapy", "washout", "concurrent_medication", "comorbidity",
    "pregnancy", "consent", "required_test", "screening_instrument", "administrative", "other",
]
Comparison = Literal[">=", "<=", ">", "<", "="]
NUMERIC_OPERATORS = frozenset(get_args(Comparison))
Qualifier = Literal[
    "active", "history", "untreated", "treated", "stable", "symptomatic", "asymptomatic", "uncontrolled",
    "clinically_significant", "requiring_treatment", "known", "suspected", "severe", "chronic", "recurrent",
]
AppliesTo = Literal[
    "all", "women_of_childbearing_potential", "men_with_partners_of_childbearing_potential",
    "men", "women", "people_with_hiv", "people_with_hbv_or_hcv", "people_with_brain_metastases",
    "limited_stage", "extensive_stage", "prior_treated_patients", "other",
]
TimeUnit = Literal["days", "weeks", "months", "years"]
TimeAnchor = Literal[
    "enrollment", "randomization", "first_dose", "screening", "diagnosis", "last_prior_treatment",
    "end_of_study_treatment", "not_stated", "other",
]


class TimeWindow(Model):
    relation: Literal["within", "at_least", "until"] = Field(
        description="within: in the N units before/after the anchor; at_least: N or more units since; until: up to N units after."
    )
    amount: float = Field(gt=0)
    unit: TimeUnit
    anchor: TimeAnchor
    text: str = Field(description="The time phrase as written.")


class CriterionV3(Model):
    """A criterion that points at its line instead of quoting it: the build fills in the line's text."""

    line: int = Field(description="Number of the line this comes from.")
    section: Literal["inclusion", "exclusion"] = Field(description="Where the registry lists it (decided by the model for unsectioned lines).")
    effect: Literal["required", "excluded"] = Field(
        description="What having the concept does: required to join, or rules a person out."
    )
    type: CriterionTypeV2
    concept: str = Field(description="One thing, named positively: 'brain metastases', never 'no brain metastases' or 'X or Y'.")
    qualifiers: list[Qualifier] = Field(default_factory=list)
    operator: Comparison | None = None
    value: float | None = None
    unit: str | None = None
    time_window: TimeWindow | None = None
    applies_to: AppliesTo = "all"
    any_of_group: int | None = Field(
        default=None, description="Criteria sharing a number are alternatives: meeting any one of them is enough."
    )
    drugs: list[str] = Field(default_factory=list, description="Specific drugs named, by generic name.")


# v2 came first and quoted each line; v3 points at the line instead. The build fills the quote in, so both are shown
# as a CriterionV2. (Class names and descriptions are part of the paid tasks' cache keys: renaming re-bills.)
class CriterionV2(CriterionV3):
    source_text: str = Field(description="Exact words from the line, copied character for character.")


class NonCriterion(Model):
    line: int
    kind: Literal["heading", "note", "definition", "reference", "example"]


# --- processed output for the website -----------------------------------------

Direction = Literal["further_along", "earlier_stage", "other"]


class AiSummary(Model):
    text: str
    status: ValidationStatus
    provenance: Provenance
    judge_faithful: int | None = None
    judge_notes: str | None = None


class DisplayCriterion(Model):
    """One extracted criterion as the site shows it, from either extraction version."""
    lines: list[int] = Field(min_length=1, description="Criteria lines it came from; several when repeats were merged.")
    section: Literal["inclusion", "exclusion"]
    effect: Literal["required", "excluded"]
    type: str
    concept: str = Field(description="The concept as the extractor named it.")
    concept_ids: list[str] = derived("Concept-list entries it links to (free matching only; empty if none matched).", default_factory=list)
    qualifiers: list[str] = Field(default_factory=list)
    operator: str | None = None
    value: float | None = None
    unit: str | None = None
    time_window: str | None = Field(None, description="The time limit as written.")
    applies_to: str = "all"
    any_of_group: int | None = None
    drugs: list[str] = Field(default_factory=list)
    source_text: str
    cohorts: list[str] = derived("Cohorts its lines fall under, from headings such as 'Inclusion Criteria (Cohort A)'.", default_factory=list)


class AiEligibility(Model):
    criteria: list[DisplayCriterion]
    unsectioned_lines: list[int] = derived(
        "Criteria lines with no inclusion/exclusion header in the registry; the AI assigned their section."
    )
    status: ValidationStatus
    provenance: Provenance
    cohort_count: int = derived("Distinct cohorts named in the criteria headings; 0 if none.", default=0)


class ConceptSummary(Model):
    id: str
    label: str
    definition: str
    types: list[str]
    synonyms: list[str] = Field(default_factory=list, description="Other names for the concept, e.g. ECOG, ANC; search matches them.")
    study_count: int = derived("Enriched studies with at least one criterion linked to this concept.")


class ConceptsFile(Model):
    version: str
    concepts: list[ConceptSummary]


class AiTag(Model):
    id: str
    label: str
    type: str
    evidence_text: str = Field(description="The AI's quote, or for source \"treatment\" the listed treatment that implies the tag.")
    source: Literal["ai", "treatment"] = "ai"


class AiTags(Model):
    tags: list[AiTag]
    status: ValidationStatus
    provenance: Provenance


class Setting(Model):
    """Who a study is for: stage and line of treatment, each with the quote it rests on (AI, checked by code)."""
    applies: Literal["treatment", "not_applicable"]
    applies_evidence: str | None = None
    stage: Stage
    stage_evidence: str | None = None
    line: Line
    lines: list[SingleLine] = Field(default_factory=list, description="The lines, when line is more_than_one.")
    line_evidence: str | None = None
    status: ValidationStatus
    provenance: Provenance


class Enrichment(Model):
    summary: AiSummary | None = None
    eligibility: AiEligibility | None = None
    tags: AiTags | None = None
    setting: Setting | None = None


TermKind = Literal["condition", "tag", "keyword", "drug"]


class Term(Model):
    key: str = Field(description='"mesh:<MeSH id>", "tag:<tag id>", "kw:<keyword>", or "drug:rxcui:<id>" / "drug:ncit:<code>" / "drug:name:<name>"')
    label: str
    kind: TermKind
    sources: list[Literal["mesh", "tag", "keyword", "treatment"]] = Field(default_factory=list, description="Where the topic comes from; several when a keyword or tag matched a MeSH term.")
    evidence: str | None = Field(None, description="For AI tags: the quote the tag rests on; for treatment-implied tags: the treatment.")
    intervention: str | None = Field(None, description="For drugs: the intervention name as the registry lists it.")
    other_count: int = derived("Other cached studies with the same key.", default=0)


class Related(Model):
    nct_id: str
    title: str
    phase_label: str
    status_label: str
    relation: Literal["same_sponsor", "shared_term", "similar_eligibility"]
    term: str | None = Field(None, description="Term key, for shared_term links.")
    reason: str
    direction: Direction = derived("Where the linked study is relative to this one: further along, earlier stage, or not comparable.")


class EnrollmentBucket(Model):
    label: str
    min: int
    max: int | None
    count: int = 0


class ProcessedStudy(Model):
    study: Study
    enrichment: Enrichment | None = None
    terms: list[Term] = Field(default_factory=list)
    related: list[Related] = Field(default_factory=list)
    enrollment_bucket: str | None = derived("Size bucket relative to all SCLC studies.")
    sponsor_study_count: int = derived("Cached studies with the same lead sponsor, this one included.", default=0)
    in_universe: bool = derived("In the small cell lung cancer set that the overview counts cover.", default=True)
    drug_classes: list[DrugClass] = derived("Kinds of treatment the study tests, from drug codes and registry terms.",
                                            default_factory=lambda: ["none"])


class IndexLimit(Model):
    """A numeric limit a study states as a requirement to join, e.g. ECOG performance status <= 1 points."""
    concept_id: str
    operator: str
    value: float
    unit: str | None = None


class IndexRow(Model):
    nct_id: str
    title: str
    summary: str | None = None
    study_type: StudyType
    phase_label: str
    phase_rank: int | None
    status: str
    status_label: str
    status_group: str
    enrollment_count: int | None
    enrollment_type: DateType | None
    enrollment_bucket: str | None
    start: str | None
    sponsor: str | None
    sponsor_key: str | None = derived("Lowercased, single-spaced sponsor name, for the sponsor filter.", default=None)
    terms: list[str] = derived("Term keys (MeSH, tags, keywords, drugs), for the topic and drug filters.", default_factory=list)
    conditions: list[str]
    tags: list[str]
    concepts: list[str] = derived("Concept-list ids linked from the study's eligibility criteria.", default_factory=list)
    phases: list[str] = derived("Registry phase codes (EARLY_PHASE1, PHASE1 ... PHASE4); empty when not phased.",
                                default_factory=list)
    limits: list[IndexLimit] = derived("Numeric limits stated as requirements to join, from AI-extracted criteria.",
                                       default_factory=list)
    enriched: bool = Field(description="Has an AI summary or AI-structured eligibility.")
    in_universe: bool = derived("In the small cell lung cancer set that the overview counts cover.", default=True)
    stage: Stage = Field("not_stated", description="SCLC stage the study enrolls (AI, quoted on the study page).")
    line: Line = Field("not_stated", description="Line of treatment (AI, quoted on the study page).")
    lines: list[SingleLine] = derived("The single lines a study covers: [line], or several for more_than_one.",
                                      default_factory=list)
    drug_classes: list[DrugClass] = derived("Kinds of treatment the study tests, from drug codes and registry terms.",
                                            default_factory=lambda: ["none"])
    start_year: int | None = derived("Year the study started or is expected to start.", default=None)


class IndexFile(Model):
    generated_at: str
    data_timestamp: str | None
    taxonomy_version: str
    studies: list[IndexRow]


class PhaseStatusCell(Model):
    phase_label: str
    status_group: str
    count: int


class YearCount(Model):
    year: int
    count: int


class TermSummary(Model):
    key: str
    label: str
    kind: TermKind
    study_count: int = derived("Cached studies with this key.")


class TermsFile(Model):
    terms: list[TermSummary]


class Aggregates(Model):
    generated_at: str
    data_timestamp: str | None
    universe_count: int
    cached_count: int
    enriched_count: int
    phase_order: list[str]
    status_order: list[str]
    phase_status: list[PhaseStatusCell]
    start_year: list[YearCount]
    start_year_missing: int
    enrollment_buckets: list[EnrollmentBucket]


class ConditionNode(Model):
    tree: str = Field(description="MeSH tree number: one place in the tree. A condition can have several.")
    id: str = Field(description="MeSH descriptor id, the same at each of a condition's places.")
    label: str
    trials: int = derived("Distinct trials tagged with this condition or anything beneath it here.")
    direct: int = derived("Those of them tagged with nothing narrower here.")


class ConditionTree(Model):
    data_timestamp: str | None
    mesh_edition: int
    total: int = derived("Every trial in the registry.")
    untagged: int = derived("Trials with no MeSH condition.")
    outside: int = derived("Trials whose conditions are all outside the disease and mental disorder branches.")
    nodes: list[ConditionNode]


def export_schemas(directory: Path) -> None:
    """One JSON Schema holding every model of the files the website reads (types are generated from it)."""
    from pydantic.json_schema import models_json_schema

    from pipeline.tags import Taxonomy  # imports this module, so import late

    directory.mkdir(parents=True, exist_ok=True)
    models = [Study, ProcessedStudy, IndexFile, Aggregates, Taxonomy, ConceptsFile, TermsFile, ConditionTree]
    # Serialization mode marks fields with defaults as required, which they are in the written files.
    _, combined = models_json_schema([(m, "serialization") for m in models], title="SiteData")
    for definition in combined["$defs"].values():  # property titles would become one TS alias per field
        for prop in definition.get("properties", {}).values():
            prop.pop("title", None)
    (directory / "all.schema.json").write_text(json.dumps(combined, indent=2, sort_keys=True) + "\n")
