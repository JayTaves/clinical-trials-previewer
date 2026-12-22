import type { IndexRow } from "./types";

/**
 * The Overview page's counts and the study list's matching filters, from one definition: every chart part's
 * count is the number of rows `matchesOverview` keeps for that part's link. Both count only small cell lung
 * cancer studies (`in_universe`).
 */
export type Stage = IndexRow["stage"];
export type Line = IndexRow["line"];
export type DrugClass = IndexRow["drug_classes"][number];

export const STAGE_ORDER: Stage[] = ["limited", "extensive", "both", "not_stated", "not_applicable"];
export const STAGE_LABELS: Record<Stage, string> = {
  limited: "Limited only",
  extensive: "Extensive only",
  both: "Either stage",
  not_stated: "Stage not stated",
  not_applicable: "Not a treatment study",
};
export const LINE_ORDER: Line[] = ["first_line", "maintenance", "relapsed", "more_than_one", "not_stated"];
export const LINE_LABELS: Record<Line, string> = {
  first_line: "First-line",
  maintenance: "Maintenance",
  relapsed: "Relapsed",
  more_than_one: "More than one line",
  not_stated: "Line not stated",
  not_applicable: "Not a treatment study",
};
export const CLASS_ORDER: DrugClass[] = ["platinum", "other_chemo", "checkpoint", "dll3", "other_targeted", "radiation", "other_drug", "none"];
export const CLASS_LABELS: Record<DrugClass, string> = {
  platinum: "Platinum chemotherapy",
  other_chemo: "Etoposide and other chemotherapy",
  checkpoint: "Checkpoint inhibitor",
  dll3: "DLL3-targeted",
  other_targeted: "Other targeted or antibody",
  radiation: "Radiation",
  other_drug: "Other or unclassified drug",
  none: "No drug or radiation listed",
};

export type OverviewFilters = { stages: string[]; lines: string[]; classes: string[]; years: number[]; wider: boolean };

const known = <T extends string>(order: readonly T[], values: string[]) => values.filter((v) => (order as readonly string[]).includes(v));

export function readOverviewFilters(params: URLSearchParams): OverviewFilters {
  return {
    stages: known(STAGE_ORDER, params.getAll("stage")),
    lines: known([...LINE_ORDER, "not_applicable"], params.getAll("line")),
    classes: known(CLASS_ORDER, params.getAll("class")),
    years: params.getAll("year").filter((v) => /^\d{4}$/.test(v)).map(Number),
    wider: params.get("wider") === "1",
  };
}

export const hasOverviewFilters = (f: OverviewFilters) =>
  f.stages.length > 0 || f.lines.length > 0 || f.classes.length > 0 || f.years.length > 0;

/** Stage and line match exactly; `wider` also lets in trials open to either stage, or to more than one line including the one asked for. */
export function matchesOverview(row: IndexRow, f: OverviewFilters): boolean {
  if (!hasOverviewFilters(f)) return true;
  if (!row.in_universe) return false;
  const stageOk = !f.stages.length || f.stages.includes(row.stage)
    || (f.wider && row.stage === "both" && f.stages.some((s) => s === "limited" || s === "extensive"));
  const lineOk = !f.lines.length || f.lines.includes(row.line)
    || (f.wider && row.line === "more_than_one" && f.lines.some((l) => (row.lines as string[]).includes(l)));
  return stageOk && lineOk
    && (!f.classes.length || f.classes.some((c) => (row.drug_classes as string[]).includes(c)))
    && (!f.years.length || (row.start_year !== null && f.years.includes(row.start_year)));
}

const field = (over: Partial<OverviewFilters>): OverviewFilters => ({ stages: [], lines: [], classes: [], years: [], wider: false, ...over });

/** How many studies the "include trials open to either stage / more than one line" link adds. */
export const widerCount = (rows: IndexRow[], f: OverviewFilters) => rows.filter((r) => matchesOverview(r, { ...f, wider: true })).length;

export type FunnelBand = { stage: Stage; count: number; lines: { line: Line; count: number }[] };

export function funnel(rows: IndexRow[]): { total: number; bands: FunnelBand[] } {
  const sclc = rows.filter((r) => r.in_universe);
  const bands = STAGE_ORDER.map((stage) => {
    const inBand = sclc.filter((r) => r.stage === stage);
    const lines = stage === "not_applicable" ? [] : LINE_ORDER.map((line) => ({ line, count: inBand.filter((r) => r.line === line).length }));
    return { stage, count: inBand.length, lines };
  });
  return { total: sclc.length, bands };
}

export function classBreakdown(rows: IndexRow[], f: OverviewFilters): { cls: DrugClass; count: number }[] {
  const kept = rows.filter((r) => matchesOverview(r, f));
  return CLASS_ORDER.map((cls) => ({ cls, count: kept.filter((r) => r.drug_classes.includes(cls)).length }));
}

export type ClassHistory = {
  years: number[];
  total: number[];
  byClass: { cls: DrugClass; counts: number[]; max: number }[];
  missingYear: number;
};

export function classHistory(rows: IndexRow[]): ClassHistory {
  const sclc = rows.filter((r) => r.in_universe);
  const dated = sclc.filter((r) => r.start_year !== null);
  const startYears = dated.map((r) => r.start_year as number);
  const years = startYears.length ? Array.from({ length: Math.max(...startYears) - Math.min(...startYears) + 1 }, (_, i) => Math.min(...startYears) + i) : [];
  const total = years.map((y) => dated.filter((r) => r.start_year === y).length);
  const byClass = CLASS_ORDER.map((cls) => {
    const counts = years.map((y) => dated.filter((r) => r.start_year === y && r.drug_classes.includes(cls)).length);
    return { cls, counts, max: Math.max(0, ...counts) };
  });
  return { years, total, byClass, missingYear: sclc.length - dated.length };
}

/** A study-list link with the given filters, keys in a fixed order. */
export function listHref(over: Partial<OverviewFilters>): string {
  const f = field(over);
  const p = new URLSearchParams();
  f.stages.forEach((v) => p.append("stage", v));
  f.lines.forEach((v) => p.append("line", v));
  f.classes.forEach((v) => p.append("class", v));
  f.years.forEach((v) => p.append("year", String(v)));
  if (f.wider) p.set("wider", "1");
  const q = p.toString();
  return q ? `/?${q}` : "/";
}
