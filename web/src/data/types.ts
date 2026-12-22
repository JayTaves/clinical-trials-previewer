/* Generated from pipeline/models.py by npm run gen:types. Do not edit. */

export interface SiteData {
  [k: string]: unknown;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Age".
 */
export interface Age {
  /**
   * Age limit as registered, e.g. "18 Years"; null means no limit.
   */
  raw: string | null;
  /**
   * The limit converted to years.
   */
  years: number | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Aggregates".
 */
export interface Aggregates {
  cached_count: number;
  data_timestamp: string | null;
  enriched_count: number;
  enrollment_buckets: EnrollmentBucket[];
  generated_at: string;
  phase_order: string[];
  phase_status: PhaseStatusCell[];
  start_year: YearCount[];
  start_year_missing: number;
  status_order: string[];
  universe_count: number;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "EnrollmentBucket".
 */
export interface EnrollmentBucket {
  count: number;
  label: string;
  max: number | null;
  min: number;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "PhaseStatusCell".
 */
export interface PhaseStatusCell {
  count: number;
  phase_label: string;
  status_group: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "YearCount".
 */
export interface YearCount {
  count: number;
  year: number;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "AiEligibility".
 */
export interface AiEligibility {
  /**
   * Distinct cohorts named in the criteria headings; 0 if none.
   */
  cohort_count: number;
  criteria: DisplayCriterion[];
  provenance: Provenance;
  status: "passed" | "flagged" | "failed" | "refused";
  /**
   * Criteria lines with no inclusion/exclusion header in the registry; the AI assigned their section.
   */
  unsectioned_lines: number[];
}
/**
 * One extracted criterion as the site shows it, from either extraction version.
 *
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "DisplayCriterion".
 */
export interface DisplayCriterion {
  any_of_group: number | null;
  applies_to: string;
  /**
   * Cohorts its lines fall under, from headings such as 'Inclusion Criteria (Cohort A)'.
   */
  cohorts: string[];
  /**
   * The concept as the extractor named it.
   */
  concept: string;
  /**
   * Concept-list entries it links to (free matching only; empty if none matched).
   */
  concept_ids: string[];
  drugs: string[];
  effect: "required" | "excluded";
  /**
   * Criteria lines it came from; several when repeats were merged.
   *
   * @minItems 1
   */
  lines: [number, ...number[]];
  operator: string | null;
  qualifiers: string[];
  section: "inclusion" | "exclusion";
  source_text: string;
  /**
   * The time limit as written.
   */
  time_window: string | null;
  type: string;
  unit: string | null;
  value: number | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Provenance".
 */
export interface Provenance {
  generated_at: string;
  /**
   * sha256 of system prompt, user prompt, prompt version, model and schema.
   */
  input_hash: string;
  /**
   * Model that produced the output (the fallback model if one served it).
   */
  model: string;
  prompt_version: string;
  validation_status: "passed" | "flagged" | "failed" | "refused";
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "AiSummary".
 */
export interface AiSummary {
  judge_faithful: number | null;
  judge_notes: string | null;
  provenance: Provenance;
  status: "passed" | "flagged" | "failed" | "refused";
  text: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "AiTag".
 */
export interface AiTag {
  /**
   * The AI's quote, or for source "treatment" the listed treatment that implies the tag.
   */
  evidence_text: string;
  id: string;
  label: string;
  source: "ai" | "treatment";
  type: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "AiTags".
 */
export interface AiTags {
  provenance: Provenance;
  status: "passed" | "flagged" | "failed" | "refused";
  tags: AiTag[];
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Arm".
 */
export interface Arm {
  intervention_names: string[];
  label: string;
  type: string | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "ConceptSummary".
 */
export interface ConceptSummary {
  definition: string;
  id: string;
  label: string;
  /**
   * Enriched studies with at least one criterion linked to this concept.
   */
  study_count: number;
  /**
   * Other names for the concept, e.g. ECOG, ANC; search matches them.
   */
  synonyms: string[];
  types: string[];
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "ConceptsFile".
 */
export interface ConceptsFile {
  concepts: ConceptSummary[];
  version: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "ConditionNode".
 */
export interface ConditionNode {
  /**
   * Those of them tagged with nothing narrower here.
   */
  direct: number;
  /**
   * MeSH descriptor id, the same at each of a condition's places.
   */
  id: string;
  label: string;
  /**
   * MeSH tree number: one place in the tree. A condition can have several.
   */
  tree: string;
  /**
   * Distinct trials tagged with this condition or anything beneath it here.
   */
  trials: number;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "ConditionTree".
 */
export interface ConditionTree {
  data_timestamp: string | null;
  mesh_edition: number;
  nodes: ConditionNode[];
  /**
   * Trials whose conditions are all outside the disease and mental disorder branches.
   */
  outside: number;
  /**
   * Every trial in the registry.
   */
  total: number;
  /**
   * Trials with no MeSH condition.
   */
  untagged: number;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Design".
 */
export interface Design {
  allocation: string | null;
  intervention_model: string | null;
  masking: string | null;
  observational_model: string | null;
  patient_registry: boolean | null;
  primary_purpose: string | null;
  time_perspective: string | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Eligibility".
 */
export interface Eligibility {
  /**
   * Eligibility criteria text, with Markdown escapes removed.
   */
  criteria_text: string | null;
  healthy_volunteers: boolean | null;
  maximum_age: Age;
  minimum_age: Age;
  sex: ("ALL" | "FEMALE" | "MALE") | null;
  /**
   * CHILD, ADULT, OLDER_ADULT.
   */
  std_ages: string[];
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Enrichment".
 */
export interface Enrichment {
  eligibility: AiEligibility | null;
  setting: Setting | null;
  summary: AiSummary | null;
  tags: AiTags | null;
}
/**
 * Who a study is for: stage and line of treatment, each with the quote it rests on (AI, checked by code).
 *
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Setting".
 */
export interface Setting {
  applies: "treatment" | "not_applicable";
  applies_evidence: string | null;
  line: "first_line" | "maintenance" | "relapsed" | "more_than_one" | "not_stated" | "not_applicable";
  line_evidence: string | null;
  /**
   * The lines, when line is more_than_one.
   */
  lines: ("first_line" | "maintenance" | "relapsed")[];
  provenance: Provenance;
  stage: "limited" | "extensive" | "both" | "not_stated" | "not_applicable";
  stage_evidence: string | null;
  status: "passed" | "flagged" | "failed" | "refused";
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Enrollment".
 */
export interface Enrollment {
  count: number | null;
  /**
   * Set when no count is registered.
   */
  missing: ("not_applicable" | "not_reported" | "stale") | null;
  /**
   * ACTUAL enrollment, or ESTIMATED (target).
   */
  type: ("ACTUAL" | "ESTIMATED") | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "FlexDate".
 */
export interface FlexDate {
  /**
   * Precision of value.
   */
  precision: "day" | "month" | "year";
  /**
   * ACTUAL or ESTIMATED (anticipated); null if not stated.
   */
  type: ("ACTUAL" | "ESTIMATED") | null;
  /**
   * Date as registered: YYYY, YYYY-MM or YYYY-MM-DD.
   */
  value: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "IndexFile".
 */
export interface IndexFile {
  data_timestamp: string | null;
  generated_at: string;
  studies: IndexRow[];
  taxonomy_version: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "IndexRow".
 */
export interface IndexRow {
  /**
   * Concept-list ids linked from the study's eligibility criteria.
   */
  concepts: string[];
  conditions: string[];
  /**
   * Kinds of treatment the study tests, from drug codes and registry terms.
   */
  drug_classes: (
    "platinum" | "other_chemo" | "checkpoint" | "dll3" | "other_targeted" | "radiation" | "other_drug" | "none"
  )[];
  /**
   * Has an AI summary or AI-structured eligibility.
   */
  enriched: boolean;
  enrollment_bucket: string | null;
  enrollment_count: number | null;
  enrollment_type: ("ACTUAL" | "ESTIMATED") | null;
  /**
   * In the small cell lung cancer set that the overview counts cover.
   */
  in_universe: boolean;
  /**
   * Numeric limits stated as requirements to join, from AI-extracted criteria.
   */
  limits: IndexLimit[];
  /**
   * Line of treatment (AI, quoted on the study page).
   */
  line: "first_line" | "maintenance" | "relapsed" | "more_than_one" | "not_stated" | "not_applicable";
  /**
   * The single lines a study covers: [line], or several for more_than_one.
   */
  lines: ("first_line" | "maintenance" | "relapsed")[];
  nct_id: string;
  phase_label: string;
  phase_rank: number | null;
  /**
   * Registry phase codes (EARLY_PHASE1, PHASE1 ... PHASE4); empty when not phased.
   */
  phases: string[];
  sponsor: string | null;
  /**
   * Lowercased, single-spaced sponsor name, for the sponsor filter.
   */
  sponsor_key: string | null;
  /**
   * SCLC stage the study enrolls (AI, quoted on the study page).
   */
  stage: "limited" | "extensive" | "both" | "not_stated" | "not_applicable";
  start: string | null;
  /**
   * Year the study started or is expected to start.
   */
  start_year: number | null;
  status: string;
  status_group: string;
  status_label: string;
  study_type: "INTERVENTIONAL" | "OBSERVATIONAL" | "EXPANDED_ACCESS";
  summary: string | null;
  tags: string[];
  /**
   * Term keys (MeSH, tags, keywords, drugs), for the topic and drug filters.
   */
  terms: string[];
  title: string;
}
/**
 * A numeric limit a study states as a requirement to join, e.g. ECOG performance status <= 1 points.
 *
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "IndexLimit".
 */
export interface IndexLimit {
  concept_id: string;
  operator: string;
  unit: string | null;
  value: number;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Intervention".
 */
export interface Intervention {
  name: string;
  other_names: string[];
  type: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Locations".
 */
export interface Locations {
  /**
   * Distinct site countries, sorted.
   */
  countries: string[];
  /**
   * Number of registered sites.
   */
  site_count: number;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "MeshTerm".
 */
export interface MeshTerm {
  id: string;
  term: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "PhaseInfo".
 */
export interface PhaseInfo {
  /**
   * Display label, e.g. "Phase 1/2", "Not phased", "Observational".
   */
  label: string;
  /**
   * Why there is no phase, when there isn't one.
   */
  missing: ("not_applicable" | "not_reported" | "stale") | null;
  /**
   * Phases as registered; combined phases list both, e.g. PHASE1 + PHASE2.
   */
  phases: ("EARLY_PHASE1" | "PHASE1" | "PHASE2" | "PHASE3" | "PHASE4" | "NA")[];
  /**
   * Highest phase number (Early Phase 1 = 0, Phase 1 = 1, ... Phase 4 = 4); null when the study is not phased.
   */
  rank: number | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "ProcessedStudy".
 */
export interface ProcessedStudy {
  /**
   * Kinds of treatment the study tests, from drug codes and registry terms.
   */
  drug_classes: (
    "platinum" | "other_chemo" | "checkpoint" | "dll3" | "other_targeted" | "radiation" | "other_drug" | "none"
  )[];
  enrichment: Enrichment | null;
  /**
   * Size bucket relative to all SCLC studies.
   */
  enrollment_bucket: string | null;
  /**
   * In the small cell lung cancer set that the overview counts cover.
   */
  in_universe: boolean;
  related: Related[];
  /**
   * Cached studies with the same lead sponsor, this one included.
   */
  sponsor_study_count: number;
  study: Study;
  terms: Term[];
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Related".
 */
export interface Related {
  /**
   * Where the linked study is relative to this one: further along, earlier stage, or not comparable.
   */
  direction: "further_along" | "earlier_stage" | "other";
  nct_id: string;
  phase_label: string;
  reason: string;
  relation: "same_sponsor" | "shared_term" | "similar_eligibility";
  status_label: string;
  /**
   * Term key, for shared_term links.
   */
  term: string | null;
  title: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Study".
 */
export interface Study {
  acronym: string | null;
  arms: Arm[];
  brief_summary: string | null;
  brief_title: string;
  collaborators: string[];
  /**
   * MeSH terms mapped by ClinicalTrials.gov.
   */
  condition_mesh: MeshTerm[];
  /**
   * Conditions as written by the sponsor.
   */
  conditions: string[];
  dates: StudyDates;
  design: Design;
  detailed_description: string | null;
  eligibility: Eligibility;
  enrollment: Enrollment;
  has_results: boolean;
  intervention_mesh: MeshTerm[];
  /**
   * Broader MeSH terms above the intervention terms, e.g. Platinum Compounds.
   */
  intervention_mesh_ancestors: MeshTerm[];
  interventions: Intervention[];
  keywords: string[];
  lead_sponsor: Sponsor | null;
  locations: Locations;
  nct_id: string;
  official_title: string | null;
  phase: PhaseInfo;
  /**
   * Other registry IDs, e.g. EudraCT.
   */
  secondary_ids: SecondaryId[];
  status: StatusInfo;
  study_type: "INTERVENTIONAL" | "OBSERVATIONAL" | "EXPANDED_ACCESS";
  /**
   * Link to the official record on ClinicalTrials.gov.
   */
  url: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "StudyDates".
 */
export interface StudyDates {
  completion: FlexDate | null;
  first_posted: FlexDate | null;
  last_update_posted: FlexDate | null;
  primary_completion: FlexDate | null;
  start: FlexDate | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Sponsor".
 */
export interface Sponsor {
  name: string;
  /**
   * INDUSTRY, NIH, OTHER_GOV, OTHER, ...
   */
  sponsor_class: string | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "SecondaryId".
 */
export interface SecondaryId {
  domain: string | null;
  id: string;
  type: string | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "StatusInfo".
 */
export interface StatusInfo {
  /**
   * Status family for charts and filters: Not yet recruiting, Recruiting, Active, not recruiting, Completed, Stopped early, Unknown status, Expanded access.
   */
  group: string;
  /**
   * Readable status label.
   */
  label: string;
  /**
   * lastKnownStatus, given when overall status is UNKNOWN.
   */
  last_known: string | null;
  /**
   * overallStatus as registered, e.g. RECRUITING, COMPLETED, UNKNOWN.
   */
  overall: string;
  /**
   * True when the status is UNKNOWN: the sponsor has not verified the record in 2+ years.
   */
  stale: boolean;
  /**
   * Free-text reason for terminated, suspended or withdrawn studies.
   */
  why_stopped: string | null;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Term".
 */
export interface Term {
  /**
   * For AI tags: the quote the tag rests on; for treatment-implied tags: the treatment.
   */
  evidence: string | null;
  /**
   * For drugs: the intervention name as the registry lists it.
   */
  intervention: string | null;
  /**
   * "mesh:<MeSH id>", "tag:<tag id>", "kw:<keyword>", or "drug:rxcui:<id>" / "drug:ncit:<code>" / "drug:name:<name>"
   */
  key: string;
  kind: "condition" | "tag" | "keyword" | "drug";
  label: string;
  /**
   * Other cached studies with the same key.
   */
  other_count: number;
  /**
   * Where the topic comes from; several when a keyword or tag matched a MeSH term.
   */
  sources: ("mesh" | "tag" | "keyword" | "treatment")[];
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Tag".
 */
export interface Tag {
  definition: string;
  /**
   * Drug names that imply this tag when a study lists one.
   */
  drugs: string[];
  id: string;
  label: string;
  status: "active" | "candidate" | "deprecated";
  synonyms: string[];
  type: "setting" | "treatment" | "biomarker" | "population" | "scope" | "design";
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "Taxonomy".
 */
export interface Taxonomy {
  tags: Tag[];
  version: string;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "TermSummary".
 */
export interface TermSummary {
  key: string;
  kind: "condition" | "tag" | "keyword" | "drug";
  label: string;
  /**
   * Cached studies with this key.
   */
  study_count: number;
}
/**
 * This interface was referenced by `SiteData`'s JSON-Schema
 * via the `definition` "TermsFile".
 */
export interface TermsFile {
  terms: TermSummary[];
}
