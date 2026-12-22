/**
 * Every field the pipeline adds or changes, shown on the Data processing page. A test checks that
 * every schema property marked "x-derived" is listed here, so this page can't fall out of date.
 */
interface DerivedField {
  key: string; // "<Model>.<field>" in the JSON Schema
  field: string; // where it appears in a study record
  how: string;
}

export const DERIVED_FIELDS: DerivedField[] = [
  {
    key: "ProcessedStudy.drug_classes",
    field: "drug_classes",
    how: "The kinds of treatment a study tests (platinum chemotherapy, a checkpoint inhibitor, a DLL3-targeted drug, radiation…), from the tag list's drug lists, each drug's standard codes (RxNorm and ATC), keywords and drug-name stems (-tinib, -limab, -tecan), and the registry's own drug terms. No AI. A study with no drug or radiation is \"No drug or radiation listed\".",
  },
  {
    key: "IndexRow.drug_classes",
    field: "drug_classes (study list)",
    how: "The same drug classes, for the Overview page's drug history and the study list's drug class filter.",
  },
  {
    key: "IndexRow.lines",
    field: "lines (study list)",
    how: "The lines of treatment a study covers: its one line, or each line of a study open to more than one.",
  },
  {
    key: "IndexRow.start_year",
    field: "start_year (study list)",
    how: "The year of the study's start date (actual or expected), for the Overview page and the start year filter.",
  },
  {
    key: "DisplayCriterion.concept_ids",
    field: "enrichment.eligibility.criteria[].concept_ids",
    how: "Each AI-extracted criterion linked to the site's concept list, by matching its wording against the list's names, synonyms and every wording seen before, or a named drug through its standard drug class. Different wordings of the same requirement link to the same concept.",
  },
  {
    key: "IndexRow.concepts",
    field: "concepts (study list)",
    how: "Every concept a study's eligibility criteria link to; used to filter the study list by requirement.",
  },
  {
    key: "ConceptSummary.study_count",
    field: "concepts.json: study_count",
    how: "How many AI-enriched studies have at least one criterion linked to the concept.",
  },
  { key: "ConditionNode.direct", field: "Condition tree: trials with no narrower group", how: "Trials counted at a place in the condition tree that aren't tagged with anything beneath it there." },
  { key: "ConditionNode.trials", field: "Condition tree: trials", how: "Distinct trials tagged with a condition or anything beneath it in the MeSH tree. A trial can count in several groups." },
  { key: "ConditionTree.outside", field: "Condition tree: trials outside it", how: "Trials whose MeSH conditions are all outside the disease and mental disorder branches." },
  { key: "ConditionTree.total", field: "Condition tree: all trials", how: "Every trial in the registry on the data date." },
  { key: "ConditionTree.untagged", field: "Condition tree: untagged trials", how: "Trials ClinicalTrials.gov gave no MeSH condition." },
  {
    key: "DisplayCriterion.cohorts",
    field: "enrichment.eligibility.criteria[].cohorts",
    how: 'The cohorts a criterion\'s lines fall under, read from headings such as "Inclusion Criteria (Cohort A)". Criteria a multi-cohort trial repeats word for word under each cohort are merged into one, keeping every source line.',
  },
  {
    key: "AiEligibility.cohort_count",
    field: "enrichment.eligibility.cohort_count",
    how: "How many distinct cohorts the criteria headings name; 0 when there are none.",
  },
  {
    key: "Term.other_count",
    field: "terms[].other_count",
    how: "How many other studies on this site share the topic or drug.",
  },
  {
    key: "TermSummary.study_count",
    field: "terms.json: study_count",
    how: "How many studies on this site have the topic or drug.",
  },
  {
    key: "IndexRow.terms",
    field: "terms (study list)",
    how: "Every topic and drug key a study has: condition MeSH terms, AI tags, registry keywords (merged into a MeSH term or tag when the wording matches) and drugs, keyed by RxNorm ID, else NCI Thesaurus code, else name. Used to filter the study list.",
  },
  {
    key: "IndexRow.phases",
    field: "phases (study list)",
    how: "The registry's phase codes, without \"not applicable\". A combined Phase 1/2 study lists both, so the phase filter finds it under 1 and under 2.",
  },
  {
    key: "IndexRow.limits",
    field: "limits (study list)",
    how: "Each numeric requirement to join that the AI extracted and linked to the concept list, such as ECOG performance status ≤ 1. Used by the search's eligibility-limit suggestions; only AI-processed studies have them.",
  },
  {
    key: "IndexRow.sponsor_key",
    field: "sponsor_key (study list)",
    how: "The lead sponsor's name, lowercased with spaces squashed, so the same sponsor spelled slightly differently filters together.",
  },
  {
    key: "ProcessedStudy.sponsor_study_count",
    field: "sponsor_study_count",
    how: "How many studies on this site have the same lead sponsor, this one included.",
  },
  {
    key: "ProcessedStudy.in_universe",
    field: "in_universe",
    how: "Whether the study is among the small cell lung cancer studies the overview counts (its conditions map to that MeSH term). Studies added by hand from other cancers are false.",
  },
  {
    key: "IndexRow.in_universe",
    field: "in_universe (study list)",
    how: "The same flag on the study list, for the Cancer filter.",
  },
  { key: "Study.url", field: "url", how: "Built from the NCT ID: the official record on ClinicalTrials.gov." },
  {
    key: "PhaseInfo.label",
    field: "phase.label",
    how: 'Readable phase: combined phases are joined ("Phase 1/2"); NA becomes "Not phased"; observational and expanded-access studies have no phase and are labeled as such.',
  },
  {
    key: "PhaseInfo.rank",
    field: "phase.rank",
    how: "Highest phase as a number (Early Phase 1 = 0 … Phase 4 = 4), used to order studies. A Phase 1/2 study ranks as Phase 2.",
  },
  {
    key: "PhaseInfo.missing",
    field: "phase.missing",
    how: '"not_applicable" when the study type has no phases; "not_reported" when an interventional study gives none.',
  },
  { key: "StatusInfo.label", field: "status.label", how: "Readable version of the registry's status code." },
  {
    key: "StatusInfo.group",
    field: "status.group",
    how: 'Statuses grouped into families for filters and charts, e.g. Terminated, Withdrawn and Suspended are "Stopped early".',
  },
  {
    key: "StatusInfo.stale",
    field: "status.stale",
    how: 'True when the status is "Unknown": the sponsor hasn\'t verified the record in over two years, so its dates and status may be out of date.',
  },
  {
    key: "FlexDate.precision",
    field: "dates.*.precision",
    how: "Whether a date was registered to the day, month or year, so it is never shown more precisely than registered.",
  },
  {
    key: "Enrollment.missing",
    field: "enrollment.missing",
    how: "Set when the registry gives no participant count.",
  },
  {
    key: "Age.years",
    field: "eligibility.minimum_age.years, maximum_age.years",
    how: 'Age limits such as "18 Years" or "6 Months" converted to years.',
  },
  { key: "Locations.countries", field: "locations.countries", how: "Distinct countries of the registered sites." },
  { key: "Locations.site_count", field: "locations.site_count", how: "Number of registered sites." },
  {
    key: "ProcessedStudy.enrollment_bucket",
    field: "enrollment_bucket",
    how: "Size compared with every SCLC study on ClinicalTrials.gov: four buckets split at the quartiles of their participant counts.",
  },
  {
    key: "AiEligibility.unsectioned_lines",
    field: "enrichment.eligibility.unsectioned_lines",
    how: "Criteria lines that sit under no inclusion or exclusion header in the registry (common in older records). The AI assigned their section, and the page says so.",
  },
  {
    key: "Related.direction",
    field: "related[].direction",
    how: 'Where a related study sits relative to this one: "Further along" (later phase, or same phase and further through recruitment), "Earlier stage", or "Other" when the two can\'t be ordered (for example, a study without phases or one stopped early).',
  },
];
