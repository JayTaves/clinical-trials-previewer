import { describe, expect, it } from "vitest";
import { readJson } from "../test/fixtures";
import {
  CLASS_ORDER,
  classBreakdown,
  classHistory,
  funnel,
  LINE_ORDER,
  listHref,
  matchesOverview,
  readOverviewFilters,
  STAGE_LABELS,
  STAGE_ORDER,
  widerCount,
  type OverviewFilters,
} from "./overview";
import type { IndexFile, IndexRow } from "./types";

const rows: IndexRow[] = (readJson("index.json") as IndexFile).studies;
const f = (over: Partial<OverviewFilters> = {}): OverviewFilters => ({ stages: [], lines: [], classes: [], years: [], wider: false, ...over });
const row = (over: Partial<IndexRow> = {}): IndexRow =>
  ({ ...rows[0], in_universe: true, stage: "not_stated", line: "not_stated", lines: [], drug_classes: ["none"], start_year: 2020, ...over });
const listed = (rs: IndexRow[], filters: OverviewFilters) => rs.filter((r) => matchesOverview(r, filters)).length;

describe("overview counts", () => {
  it("every funnel segment's count equals the list length its link gives", () => {
    const { total, bands } = funnel(rows);
    expect(total).toBe(rows.filter((r) => r.in_universe).length);
    for (const b of bands) {
      expect(listed(rows, f({ stages: [b.stage] }))).toBe(b.count);
      for (const l of b.lines) expect(listed(rows, f({ stages: [b.stage], lines: [l.line] }))).toBe(l.count);
    }
  });

  it("every history bar's count equals the list length its link gives", () => {
    const h = classHistory(rows);
    h.byClass.forEach(({ cls, counts }) =>
      counts.forEach((n, i) => expect(listed(rows, f({ classes: [cls], years: [h.years[i]] }))).toBe(n)));
    h.total.forEach((n, i) => expect(rows.filter((r) => r.in_universe && r.start_year === h.years[i]).length).toBe(n));
  });

  it("bands sum to the total and lines sum to their band", () => {
    const { total, bands } = funnel(rows);
    expect(bands.map((b) => b.stage)).toEqual(STAGE_ORDER);
    expect(bands.reduce((s, b) => s + b.count, 0)).toBe(total);
    for (const b of bands) {
      if (b.stage === "not_applicable") expect(b.lines).toEqual([]);
      else {
        expect(b.lines.map((l) => l.line)).toEqual(LINE_ORDER);
        expect(b.lines.reduce((s, l) => s + l.count, 0)).toBe(b.count);
      }
    }
  });

  it("years run continuously and include years after the current one", () => {
    const h = classHistory([row({ start_year: 2001 }), row({ start_year: 2027 }), row({ start_year: null })]);
    expect(h.years).toEqual(Array.from({ length: 27 }, (_, i) => 2001 + i));
    expect(h.missingYear).toBe(1);
    expect(h.byClass.map((c) => c.cls)).toEqual(CLASS_ORDER);
    expect(h.byClass.find((c) => c.cls === "none")?.max).toBe(1);
  });

  it("other-cancer rows are never counted or matched", () => {
    expect(funnel([row({ in_universe: false })]).total).toBe(0);
    expect(classHistory([row({ in_universe: false })]).years).toEqual([]);
    expect(matchesOverview(row({ in_universe: false, stage: "extensive" }), f({ stages: ["extensive"] }))).toBe(false);
    expect(matchesOverview(row({ in_universe: false }), f())).toBe(true); // no overview filter: the list is unchanged
  });

  it("wider adds either-stage and more-than-one-line rows", () => {
    const both = row({ stage: "both" });
    const multi = row({ line: "more_than_one", lines: ["first_line", "relapsed"] });
    expect(matchesOverview(both, f({ stages: ["extensive"] }))).toBe(false);
    expect(matchesOverview(both, f({ stages: ["extensive"], wider: true }))).toBe(true);
    expect(matchesOverview(multi, f({ lines: ["relapsed"], wider: true }))).toBe(true);
    expect(matchesOverview(multi, f({ lines: ["maintenance"], wider: true }))).toBe(false);
    expect(widerCount([both, multi, row({ stage: "extensive" })], f({ stages: ["extensive"] }))).toBe(2);
  });

  it("values within a filter are OR'd and filters are AND'd", () => {
    const a = row({ stage: "limited", drug_classes: ["platinum"] });
    const b = row({ stage: "extensive", drug_classes: ["checkpoint"] });
    expect(listed([a, b], f({ stages: ["limited", "extensive"] }))).toBe(2);
    expect(listed([a, b], f({ stages: ["limited", "extensive"], classes: ["checkpoint"] }))).toBe(1);
  });

  it("class breakdown counts classes within the matching rows", () => {
    const rs = [row({ stage: "limited", drug_classes: ["platinum", "other_chemo"] }), row({ stage: "limited", drug_classes: ["platinum"] }),
      row({ stage: "extensive", drug_classes: ["checkpoint"] })];
    expect(classBreakdown(rs, f({ stages: ["limited"] })).filter((c) => c.count > 0)).toEqual([
      { cls: "platinum", count: 2 }, { cls: "other_chemo", count: 1 }]);
  });
});

describe("overview links", () => {
  it("reads filters from the URL and writes them back in a fixed order", () => {
    const params = new URLSearchParams("year=2019&class=checkpoint&line=relapsed&stage=extensive&stage=both&wider=1");
    const parsed = readOverviewFilters(params);
    expect(parsed).toEqual({ stages: ["extensive", "both"], lines: ["relapsed"], classes: ["checkpoint"], years: [2019], wider: true });
    expect(listHref(parsed)).toBe("/?stage=extensive&stage=both&line=relapsed&class=checkpoint&year=2019&wider=1");
    expect(listHref({ stages: ["extensive"], lines: ["relapsed"] })).toBe("/?stage=extensive&line=relapsed");
  });

  it("ignores unknown values", () => {
    expect(readOverviewFilters(new URLSearchParams("stage=bogus&year=abc&class=x"))).toEqual(f());
  });

  it("labels say exactly what each band holds", () => {
    expect(STAGE_LABELS.extensive).toBe("Extensive only");
    expect(STAGE_LABELS.both).toBe("Either stage");
    expect(STAGE_LABELS.not_applicable).toBe("Not a treatment study");
  });
});
