import { describe, expect, it } from "vitest";
import { crit, rawFixture } from "../../test/fixtures";
import type { DisplayCriterion, Study } from "../../data/types";
import { groupCriteria, initiallyOpen, type Grouped } from "./group";

const study = (eligibility: Partial<Study["eligibility"]>): Study => {
  const s = rawFixture("NCT06590857");
  return { ...s, eligibility: { ...s.eligibility, ...eligibility } };
};
const noAge = { raw: null, years: null };
const keys = (g: { key: string }[]) => g.map((x) => x.key);

describe("groupCriteria", () => {
  it("hides the age rule when the registry gives an age", () => {
    const out = groupCriteria([crit({ type: "age", operator: ">=", value: 18 })], study({ minimum_age: { raw: "18 Years", years: 18 } }));
    expect(out.required).toEqual([]);
  });

  it("keeps the age rule when it does not", () => {
    const out = groupCriteria([crit({ type: "age", operator: ">=", value: 18 })], study({ minimum_age: noAge, maximum_age: noAge }));
    expect(keys(out.required)).toEqual(["age_sex"]);
  });

  it("hides the sex rule only when the registry restricts sex", () => {
    const rule = [crit({ type: "sex", concept: "female" })];
    expect(groupCriteria(rule, study({ sex: "FEMALE" })).required).toEqual([]);
    expect(keys(groupCriteria(rule, study({ sex: "ALL" })).required)).toEqual(["age_sex"]);
  });

  it("sends consent to logistics whatever its effect", () => {
    const out = groupCriteria([
      crit({ type: "consent" }),
      crit({ effect: "excluded", type: "other", concept_ids: ["other_clinical_trial"] }),
      crit({ type: "comorbidity" }),
    ], study({}));
    expect(out.logistics).toHaveLength(2);
    expect(keys(out.required)).toEqual(["comorbidity"]);
    expect(out.excluded).toEqual([]);
  });

  it("puts lab_threshold and organ_function in one Lab values group", () => {
    const out = groupCriteria([crit({ type: "lab_threshold" }), crit({ type: "organ_function" })], study({}));
    expect(out.required.map((g) => [g.key, g.label, g.criteria.length])).toEqual([["lab", "Lab values", 2]]);
  });

  it("keeps an any_of group together, in the group of its first member", () => {
    const out = groupCriteria([
      crit({ type: "performance_status", any_of_group: 1 }),
      crit({ type: "other", any_of_group: 1 }),
    ], study({}));
    expect(out.required.map((g) => [g.key, g.criteria.length])).toEqual([["performance_status", 2]]);
  });

  it("orders groups and omits empty ones", () => {
    const out = groupCriteria([crit({ type: "pregnancy" }), crit({ type: "condition" }), crit({ type: "mystery" })], study({}));
    expect(keys(out.required)).toEqual(["condition", "pregnancy", "other"]);
  });
});

describe("initiallyOpen", () => {
  const g = (key: string, criteria: DisplayCriterion[]) => ({ key, label: key, criteria });
  const n = (k: number) => Array.from({ length: k }, () => crit({}));
  const grouped = (over: Partial<Grouped>): Grouped => ({ required: [], excluded: [], logistics: [], ...over });

  it("opens one-row groups and the only group in a section", () => {
    const open = initiallyOpen(grouped({
      required: [g("condition", n(1)), g("comorbidity", n(3))],
      excluded: [g("lab", n(5))],
    }));
    expect([...open].sort()).toEqual(["excluded-lab", "required-condition"]);
  });

  it("counts an either/or group as one row", () => {
    const open = initiallyOpen(grouped({
      required: [g("performance_status", [crit({ any_of_group: 1 }), crit({ any_of_group: 1 })]), g("other", n(2))],
    }));
    expect([...open]).toEqual(["required-performance_status"]);
  });

  it("opens logistics only when it has one row", () => {
    expect(initiallyOpen(grouped({ logistics: n(1) })).has("logistics")).toBe(true);
    expect(initiallyOpen(grouped({ logistics: n(3) })).has("logistics")).toBe(false);
  });
});
