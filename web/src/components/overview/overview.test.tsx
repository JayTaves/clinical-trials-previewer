import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { classHistory, funnel, listHref } from "../../data/overview";
import type { IndexRow } from "../../data/types";
import { readJson } from "../../test/fixtures";
import { binYears } from "./binYears";
import { DrugHistoryChart } from "./DrugHistoryChart";
import { SettingChart } from "./SettingChart";

const base: IndexRow = readJson("index.json").studies[0];
const row = (over: Partial<IndexRow>): IndexRow =>
  ({ ...base, in_universe: true, stage: "not_stated", line: "not_stated", lines: [], drug_classes: ["none"], start_year: 2020, ...over });
const many = (n: number, over: Partial<IndexRow>) => Array.from({ length: n }, () => row(over));

const ROWS: IndexRow[] = [
  ...many(6, { stage: "extensive", line: "relapsed", drug_classes: ["dll3"], start_year: 2022 }),
  ...many(3, { stage: "extensive", line: "first_line", drug_classes: ["platinum", "other_chemo", "checkpoint"], start_year: 2019 }),
  ...many(2, { stage: "both", line: "relapsed", lines: ["relapsed"], drug_classes: ["other_chemo"], start_year: 2010 }),
  ...many(1, { stage: "limited", line: "first_line", drug_classes: ["platinum", "radiation"], start_year: 2005 }),
  ...many(2, { stage: "not_applicable", line: "not_applicable", drug_classes: ["none"], start_year: null }),
  ...many(4, { stage: "not_stated", line: "not_stated", drug_classes: ["other_drug"], start_year: 2015 }),
  row({ in_universe: false, stage: "extensive", line: "relapsed" }),
];
const renderIn = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("SettingChart", () => {
  it("each segment's spoken name starts with its visible text", () => {
    const { container } = renderIn(<SettingChart rows={ROWS} />);
    const words = (t: string) => t.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
    const segs = [...container.querySelectorAll<HTMLButtonElement>("button.seg")];
    expect(segs.length).toBeGreaterThan(5);
    for (const b of segs) {
      const visible = words(b.querySelector(".seg-label")!.textContent!);
      expect(words(b.getAttribute("aria-label")!).slice(0, visible.length)).toEqual(visible);
    }
  });

  it("has one button per non-empty stage and line segment, and a table row for each", async () => {
    renderIn(<SettingChart rows={ROWS} />);
    const chart = screen.getByRole("group", { name: /Who the trials are for/ });
    const { bands } = funnel(ROWS);
    const segments = bands.filter((b) => b.count).length + bands.flatMap((b) => b.lines).filter((l) => l.count).length;
    expect(within(chart).getAllByRole("button")).toHaveLength(segments);
    await userEvent.click(screen.getByRole("button", { name: "Show as table" }));
    const table = screen.getByRole("table", { name: /Who the trials are for/ });
    expect(within(table).getAllByRole("row")).toHaveLength(1 + segments);
    expect(within(table).getByRole("link", { name: /Extensive only, relapsed: 6 studies/ })).toHaveAttribute(
      "href", listHref({ stages: ["extensive"], lines: ["relapsed"] }));
  });

  it("selecting a segment shows its drug classes and a link to exactly its studies", async () => {
    renderIn(<SettingChart rows={ROWS} />);
    await userEvent.click(screen.getByRole("button", { name: "3 First-line, extensive only" }));
    const panel = screen.getByRole("region", { name: /Extensive only, first-line/ });
    expect(within(panel).getByRole("link", { name: "Show these 3 studies" })).toHaveAttribute("href", "/?stage=extensive&line=first_line");
    expect(within(panel).getByText("Checkpoint inhibitor")).toBeInTheDocument();
    expect(within(panel).queryByRole("link", { name: /Include the/ })).not.toBeInTheDocument(); // no "either stage" first-line studies
  });

  it("offers trials open to either stage when there are some", async () => {
    renderIn(<SettingChart rows={ROWS} />);
    await userEvent.click(screen.getByRole("button", { name: "6 Relapsed, extensive only" }));
    const panel = screen.getByRole("region", { name: /Extensive only, relapsed/ });
    expect(within(panel).getByRole("link", { name: "Include the 2 open to either stage or more than one line" })).toHaveAttribute(
      "href", "/?stage=extensive&line=relapsed&wider=1");
  });

  it("a segment with 1 study out of 1,000 is still a focusable button and a table row", async () => {
    const rows = [...many(999, { stage: "extensive", line: "relapsed" }), row({ stage: "limited", line: "maintenance" })];
    renderIn(<SettingChart rows={rows} />);
    const tiny = screen.getByRole("button", { name: "1 Maintenance, limited only" });
    tiny.focus();
    expect(tiny).toHaveFocus();
    await userEvent.click(screen.getByRole("button", { name: "Show as table" }));
    expect(screen.getByRole("link", { name: /Limited only, maintenance: 1 study/ })).toBeInTheDocument();
  });

  it("never counts other-cancer studies", () => {
    renderIn(<SettingChart rows={ROWS} />);
    expect(screen.getByText(/18 small cell lung cancer studies/)).toBeInTheDocument();
  });
});

describe("DrugHistoryChart", () => {
  it("bar labels and links match classHistory", () => {
    renderIn(<DrugHistoryChart rows={ROWS} />);
    const bar = screen.getByRole("link", { name: "DLL3-targeted, 2022: 6 studies" });
    expect(bar).toHaveAttribute("href", "/?class=dll3&year=2022");
    expect(screen.getByRole("link", { name: "Checkpoint inhibitor" })).toHaveAttribute("href", "/?class=checkpoint");
    const h = classHistory(ROWS);
    expect(screen.getByText(`max ${h.byClass.find((c) => c.cls === "dll3")!.max}`, { selector: "[data-class=dll3] *" })).toBeInTheDocument();
  });

  it("says how many studies have no start year, and that early years are partial", () => {
    renderIn(<DrugHistoryChart rows={ROWS} />);
    expect(screen.getByText("Start year not stated: 2 studies")).toBeInTheDocument();
    expect(screen.getByText(/ClinicalTrials.gov began in 2000/)).toBeInTheDocument();
  });

  it("arrow keys move between a row's bars", async () => {
    renderIn(<DrugHistoryChart rows={ROWS} />);
    const first = screen.getByRole("link", { name: "Platinum chemotherapy, 2005: 1 study" });
    first.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("link", { name: "Platinum chemotherapy, 2019: 3 studies" })).toHaveFocus();
  });

  it("has a table with the same counts", async () => {
    renderIn(<DrugHistoryChart rows={ROWS} />);
    await userEvent.click(screen.getByRole("button", { name: "Show as table" }));
    const table = screen.getByRole("table", { name: /Drug classes by start year/ });
    expect(within(table).getByRole("link", { name: "6" })).toHaveAttribute("href", "/?class=dll3&year=2022");
  });

  it("bins into 2-year groups when most rows are sparse", () => {
    const sparse = classHistory([row({ start_year: 2000, drug_classes: ["platinum"] }), row({ start_year: 2003, drug_classes: ["dll3"] })]);
    const binned = binYears(sparse);
    expect(binned.groups.map((g) => g.years)).toEqual([[2000, 2001], [2002, 2003]]);
    expect(binned.byClass.find((c) => c.cls === "dll3")!.counts).toEqual([0, 1]);
    const dense = classHistory(many(10, { start_year: 2020, drug_classes: CLASS_ALL }));
    expect(binYears(dense).groups).toHaveLength(1);
  });
});

const CLASS_ALL: IndexRow["drug_classes"] = ["platinum", "other_chemo", "checkpoint", "dll3", "other_targeted", "radiation", "other_drug"];
