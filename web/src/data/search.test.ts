import { describe, expect, it } from "vitest";
import { buildVocabulary, limitKey, limitLabel, parseLimit, suggest } from "./search";
import type { ConceptSummary, IndexLimit, IndexRow, TermSummary } from "./types";

const ps = (value: number, operator = "<="): IndexLimit => ({ concept_id: "performance_status", operator, value, unit: "points" });
const row = (id: string, over: Partial<IndexRow> = {}) =>
  ({
    nct_id: id, title: id, summary: null, sponsor: "Amgen", sponsor_key: "amgen", phases: ["PHASE2"], phase_label: "Phase 2",
    status_group: "Recruiting", terms: [], tags: [], concepts: [], limits: [], ...over,
  }) as unknown as IndexRow;
const concept = (id: string, label: string, synonyms: string[] = []): ConceptSummary =>
  ({ id, label, definition: "", types: [], study_count: 0, synonyms }) as ConceptSummary;
const concepts = new Map([
  ["performance_status", concept("performance_status", "Performance status", ["ECOG", "KPS"])],
  ["brain_metastases", concept("brain_metastases", "Brain metastases")],
  ["absolute_neutrophil_count", concept("absolute_neutrophil_count", "Absolute neutrophil count", ["ANC"])],
]);
const terms: TermSummary[] = [{ key: "drug:rxcui:1", kind: "drug", label: "Durvalumab", study_count: 2 }];
const rows = [
  row("A", { concepts: ["performance_status"], limits: [ps(1), { concept_id: "absolute_neutrophil_count", operator: ">=", value: 1.5, unit: "x10^9/L" }] }),
  row("B", { concepts: ["performance_status", "brain_metastases"], limits: [ps(1)], terms: ["drug:rxcui:1"] }),
  row("C", { concepts: ["performance_status"], limits: [ps(2)], terms: ["drug:rxcui:1"], phases: [], phase_label: "Observational" }),
];
const vocab = buildVocabulary(rows, concepts, terms);

describe("search vocabulary", () => {
  it("builds limit suggestions with study counts", () => {
    const limits = vocab.filter((s) => s.kind === "limit");
    const ecog1 = limits.find((s) => s.value === "performance_status~<=~1~points")!;
    expect(ecog1).toMatchObject({ param: "limit", count: 2, label: "Performance status ≤ 1 points" });
    expect(limits.find((s) => s.value === "performance_status~<=~2~points")!.count).toBe(1);
    expect(vocab.find((s) => s.kind === "drug")).toMatchObject({ param: "term", value: "drug:rxcui:1", count: 2 });
    expect(vocab.find((s) => s.kind === "phase" && s.value === "none")!.count).toBe(1);
    expect(vocab.find((s) => s.kind === "sponsor")).toMatchObject({ value: "amgen", label: "Amgen", count: 3 });
  });

  it("ranks by words matched, then count", () => {
    const got = suggest(vocab, "low ECOG performance status");
    expect(got.length).toBeLessThanOrEqual(8);
    expect(got.slice(0, 3).map((s) => s.label)).toEqual([
      "Performance status", "Performance status ≤ 1 points", "Performance status ≤ 2 points"]);
    expect(suggest(vocab, "ecog <= 1")[0].value).toBe("performance_status~<=~1~points");
    expect(got.map((s) => s.label)).not.toContain("Brain metastases");
    expect(suggest(vocab, "anc")[0].label).toMatch(/^Absolute neutrophil count/);
    expect(suggest(vocab, "")).toEqual([]);
  });

  it("parses typed limits", () => {
    for (const q of ["ecog <= 1", "ECOG ≤1", "ecog≤ 1", "performance status <= 1"]) expect(parseLimit(q, vocab)?.value).toBe("performance_status~<=~1~points");
    expect(parseLimit("anc >= 1.5", vocab)?.value).toBe("absolute_neutrophil_count~>=~1.5~x10^9/L");
    expect(parseLimit("ecog <= 7", vocab)).toBeNull();
    expect(parseLimit("foo <= 1", vocab)).toBeNull();
    expect(parseLimit("ecog", vocab)).toBeNull();
  });

  it("keeps limits apart when only the unit differs", () => {
    const bili = (unit: string): IndexLimit => ({ concept_id: "bilirubin", operator: "<=", value: 3, unit });
    const v = buildVocabulary([row("X", { limits: [bili("x ULN")] }), row("Y", { limits: [bili("x ULN")] }), row("Z", { limits: [bili("mg/dL")] })], concepts, []);
    const got = v.filter((s) => s.kind === "limit").map((s) => [s.label, s.count]).sort();
    expect(got).toEqual([["bilirubin ≤ 3 mg/dL", 1], ["bilirubin ≤ 3 x ULN", 2]]);
  });

  it("keys and labels a limit", () => {
    expect(limitKey(ps(1))).toBe("performance_status~<=~1~points");
    expect(limitLabel({ concept_id: "x", operator: ">=", value: 1.5, unit: null }, concepts)).toBe("x ≥ 1.5");
  });
});
