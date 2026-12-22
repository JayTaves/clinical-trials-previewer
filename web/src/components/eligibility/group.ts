import type { DisplayCriterion, Study } from "../../data/types";

interface TypeGroup {
  key: string;
  label: string;
  criteria: DisplayCriterion[];
}

/** Display order and plain-language headings. Lab thresholds and organ function share one group. */
const GROUP_ORDER: [string, string][] = [
  ["age_sex", "Age and sex"],
  ["condition", "Condition"],
  ["disease_stage", "Disease stage"],
  ["treatment_response", "Response to treatment"],
  ["prior_therapy", "Earlier treatment"],
  ["washout", "Time since earlier treatment"],
  ["concurrent_medication", "Other medicines"],
  ["comorbidity", "Other health conditions"],
  ["lab", "Lab values"],
  ["performance_status", "Performance status"],
  ["life_expectancy", "Life expectancy"],
  ["required_test", "Required tests"],
  ["pregnancy", "Pregnancy and contraception"],
  ["screening_instrument", "Questionnaires"],
  ["other", "Other"],
];
const LABELS = new Map(GROUP_ORDER);
const ALIAS: Record<string, string> = { lab_threshold: "lab", organ_function: "lab", age: "age_sex", sex: "age_sex" };

const LOGISTICS_TYPES = new Set(["consent", "administrative"]);
const LOGISTICS_CONCEPTS = new Set(["informed_consent", "protocol_compliance", "other_clinical_trial"]);

function isLogistics(c: DisplayCriterion): boolean {
  return LOGISTICS_TYPES.has(c.type) || c.concept_ids.some((id) => LOGISTICS_CONCEPTS.has(id));
}

/** Age and sex are shown once, in the headline, when the registry states them. */
function hidden(c: DisplayCriterion, study: Study): boolean {
  const e = study.eligibility;
  if (c.type === "age") return Boolean(e.minimum_age.raw || e.maximum_age.raw);
  if (c.type === "sex") return Boolean(e.sex && e.sex !== "ALL");
  return false;
}

/** Units of display: a lone criterion, or an either/or group kept whole. */
export function units(criteria: DisplayCriterion[]): DisplayCriterion[][] {
  const out: DisplayCriterion[][] = [];
  const groups = new Map<number, DisplayCriterion[]>();
  for (const c of criteria) {
    if (c.any_of_group === null) out.push([c]);
    else if (groups.has(c.any_of_group)) groups.get(c.any_of_group)!.push(c);
    else {
      const g = [c];
      groups.set(c.any_of_group, g);
      out.push(g);
    }
  }
  return out;
}

export interface Grouped {
  required: TypeGroup[];
  excluded: TypeGroup[];
  logistics: DisplayCriterion[];
}

export function groupCriteria(criteria: DisplayCriterion[], study: Study): Grouped {
  const logistics: DisplayCriterion[] = [];
  const byEffect: Record<"required" | "excluded", Map<string, DisplayCriterion[]>> = { required: new Map(), excluded: new Map() };
  for (const unit of units(criteria.filter((c) => !hidden(c, study)))) {
    const first = unit[0];
    if (isLogistics(first)) {
      logistics.push(...unit);
      continue;
    }
    const key = ALIAS[first.type] ?? (LABELS.has(first.type) ? first.type : "other");
    const bucket = byEffect[first.effect];
    bucket.set(key, [...(bucket.get(key) ?? []), ...unit]);
  }
  const ordered = (m: Map<string, DisplayCriterion[]>) =>
    GROUP_ORDER.filter(([k]) => m.has(k)).map(([key, label]) => ({ key, label, criteria: m.get(key)! }));
  return { required: ordered(byEffect.required), excluded: ordered(byEffect.excluded), logistics };
}

/** Rows a group shows: each lone criterion is one row, and each either/or group is one row. */
export function rowCount(criteria: DisplayCriterion[]): number {
  return units(criteria).length;
}

/**
 * Groups that start unfolded: any group with one row (folding it hides as much as it shows), and the only group in
 * its section. The consent and logistics group stays folded unless it has one row.
 */
export function initiallyOpen(grouped: Grouped): Set<string> {
  const open = new Set<string>();
  for (const effect of ["required", "excluded"] as const) {
    const groups = grouped[effect];
    for (const g of groups) if (groups.length === 1 || rowCount(g.criteria) === 1) open.add(`${effect}-${g.key}`);
  }
  if (rowCount(grouped.logistics) === 1) open.add("logistics");
  return open;
}
