import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";
import { processed, rawFixture, readJson } from "../test/fixtures";
import { DataProcessing } from "./DataProcessing";
import { IndexPage } from "./IndexPage";
import { OverviewPage } from "./OverviewPage";
import { matchesOverview, readOverviewFilters } from "../data/overview";

const fmt = (n: number) => n.toLocaleString("en-US");
import { StudyView } from "./StudyPage";

describe("StudyView", () => {
  it("has no axe violations for an enriched study", async () => {
    const { container } = render(
      <MemoryRouter>
        <StudyView processed={processed("NCT06211036")} live={false} />
      </MemoryRouter>,
    );
    expect(await axe(container)).toHaveNoViolations();
  });

  it("links registry ids that have a known record page, and leaves sponsor codes as text", () => {
    render(
      <MemoryRouter>
        <StudyView processed={processed("NCT04155034")} live={false} />
      </MemoryRouter>,
    );
    const ids = screen.getByRole("region", { name: "Other IDs" });
    expect(within(ids).getByRole("link", { name: /NCI-2019-05338/ }).getAttribute("href")).toContain("cancer.gov");
    expect(within(ids).getByRole("link", { name: /NCI-2019-05338/ })).toHaveAccessibleName(/opens in a new tab/);
    expect(within(ids).queryByRole("link", { name: /U10CA180888/ })).toBeNull();
    expect(within(ids).queryByRole("link", { name: /S1827/ })).toBeNull();
  });

  it("the detailed description starts open", () => {
    render(
      <MemoryRouter>
        <StudyView processed={processed("NCT04155034")} live={false} />
      </MemoryRouter>,
    );
    const section = screen.getByRole("region", { name: "Detailed description" });
    expect(section.querySelector("details")).toHaveAttribute("open");
  });

  it("shows related studies in Earlier stage and Further along columns", () => {
    render(
      <MemoryRouter>
        <StudyView processed={processed("NCT06211036")} live={false} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { name: "Earlier stage" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Further along" })).toBeInTheDocument();
  });

  it("says when a cached study isn't a small cell lung cancer study", () => {
    const sclc = processed("NCT06598306");
    const other = { ...sclc, in_universe: false };
    const { unmount } = render(<MemoryRouter><StudyView processed={sclc} live={false} /></MemoryRouter>);
    expect(screen.queryByText("Not a small cell lung cancer study.")).not.toBeInTheDocument();
    unmount();
    render(<MemoryRouter><StudyView processed={other} live={false} /></MemoryRouter>);
    expect(screen.getByText("Not a small cell lung cancer study.")).toBeInTheDocument();
  });

  it("has no axe violations for a cached study without an AI summary or criteria, with empty states", async () => {
    const p = processed("NCT03556228"); // AI-read stage and line only, as every small cell lung cancer study has
    expect(p.enrichment?.summary ?? null).toBeNull();
    expect(p.enrichment?.eligibility ?? null).toBeNull();
    const { container } = render(
      <MemoryRouter>
        <StudyView processed={{ ...p, related: [] }} live={false} />
      </MemoryRouter>,
    );
    expect(screen.getByText("AI summary not available for this study.")).toBeInTheDocument();
    expect(screen.getByText(/Structured criteria aren't available/)).toBeInTheDocument();
    expect(screen.getByText("No other cached studies are related to this one.")).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("has no axe violations for a live study, and says it is live", async () => {
    const study = rawFixture("NCT07853703");
    const { container } = render(
      <MemoryRouter>
        <StudyView processed={{ study, enrichment: null, terms: [], related: [], enrollment_bucket: null, sponsor_study_count: 0, in_universe: true, drug_classes: [] }} live />
      </MemoryRouter>,
    );
    expect(screen.getByText(/shown live from ClinicalTrials.gov/)).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });
});

function Location() {
  const location = useLocation();
  return <output data-testid="location">{location.search}</output>;
}

function renderIndex(search = "") {
  return render(
    <MemoryRouter initialEntries={[`/${search}`]}>
      <Routes>
        <Route path="/" element={<><IndexPage /><Location /></>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("IndexPage", () => {
  const index = readJson("index.json");
  const aggregates = readJson("aggregates.json");
  const concepts = readJson("concepts.json");
  const terms = readJson("terms.json");
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      const body = url.endsWith("index.json") ? index : url.endsWith("concepts.json") ? concepts
        : url.endsWith("terms.json") ? terms : aggregates;
      return new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  const sclcOnly = (search: string) => index.studies.filter((r: never) => matchesOverview(r, readOverviewFilters(new URLSearchParams(search))));

  it("filters by stage and line from the URL and says small cell lung cancer only", async () => {
    renderIndex("?stage=not_stated&line=not_stated");
    expect(await screen.findByText(/Small cell lung cancer only/)).toBeInTheDocument();
    const n = sclcOnly("stage=not_stated&line=not_stated").length;
    expect(screen.getByText(`Showing ${fmt(n)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Stage not stated · Stage/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Line not stated · Line of treatment/ })).toBeInTheDocument();
  });

  it("shows 100 at a time and goes back to the first 100 when a filter changes", async () => {
    renderIndex();
    const total = index.studies.length;
    await screen.findByText(`Showing ${fmt(total)} of ${fmt(total)}`);
    const items = () => screen.getAllByRole("listitem").filter((li) => li.classList.contains("study-row")).length;
    expect(items()).toBe(Math.min(100, total));
    await userEvent.click(screen.getByRole("button", { name: /^Show \d+ more$/ }));
    expect(items()).toBe(Math.min(200, total));
    await userEvent.click(screen.getByRole("button", { name: /^Completed \d+$/ }));
    const completed = index.studies.filter((r: { status_group: string }) => r.status_group === "Completed").length;
    expect(items()).toBe(Math.min(100, completed));
    expect(screen.getByText(`Showing ${fmt(completed)} of ${fmt(total)}`)).toBeInTheDocument();
  });

  it("an old topic filter plus a stage filter keeps only small cell lung cancer studies", async () => {
    const other = index.studies.find((r: { in_universe: boolean; terms: string[] }) => !r.in_universe && r.terms.length);
    const key = other.terms.find((k: string) => index.studies.some((r: { in_universe: boolean; terms: string[] }) => r.in_universe && r.terms.includes(k)));
    renderIndex(`?term=${encodeURIComponent(key)}&stage=not_stated`);
    const n = sclcOnly("stage=not_stated").filter((r: { terms: string[] }) => r.terms.includes(key)).length;
    expect(await screen.findByText(`Showing ${fmt(n)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
    expect(screen.queryByText("Not small cell lung cancer")).not.toBeInTheDocument();
  });

  it("links to the Overview page from the lead", async () => {
    renderIndex();
    expect(await screen.findByRole("link", { name: /See how these trials split up/ })).toHaveAttribute("href", "/overview");
  });

  it("phase squares toggle, combine, and stay in the URL", async () => {
    renderIndex();
    const total = index.studies.length;
    expect(await screen.findByText(`Showing ${fmt(total)} of ${fmt(total)}`)).toBeInTheDocument();
    const inPhase = (codes: string[]) => index.studies.filter((r: { phases: string[] }) => r.phases.some((p) => codes.includes(p))).length;
    const loc = () => screen.getByTestId("location").textContent;
    await userEvent.click(screen.getByRole("button", { name: /^1,/ }));
    expect(loc()).toBe("?phase=1");
    expect(screen.getByText(`Showing ${fmt(inPhase(["PHASE1"]))} of ${fmt(total)}`)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^3,/ }));
    expect(loc()).toBe("?phase=1&phase=3");
    expect(screen.getByText(`Showing ${fmt(inPhase(["PHASE1", "PHASE3"]))} of ${fmt(total)}`)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^1,/ }));
    expect(loc()).toBe("?phase=3");
    await userEvent.click(screen.getByRole("button", { name: /^Any,/ }));
    expect(loc()).toBe("");
    expect(screen.getByText(`Showing ${fmt(total)} of ${fmt(total)}`)).toBeInTheDocument();
  });

  it("typing ecog suggests the concept and its limits", async () => {
    renderIndex();
    await screen.findByText(/^Showing/);
    await userEvent.type(screen.getByRole("combobox", { name: /Search/ }), "ecog");
    const options = within(screen.getByRole("listbox")).getAllByRole("option").map((o) => o.textContent ?? "");
    expect(options.some((t) => /^Performance status.*Eligibility mentions/.test(t))).toBe(true);
    expect(options.some((t) => /^Performance status ≤ 1 points.*Eligibility limit/.test(t))).toBe(true);
  });

  it("picking a limit adds an Eligibility limit chip and filters", async () => {
    renderIndex();
    await screen.findByText(/^Showing/);
    const box = screen.getByRole("combobox", { name: /Search/ });
    await userEvent.type(box, "ecog <= 1{Enter}");
    const key = "performance_status~<=~1~points";
    const n = index.studies.filter((r: { limits: { concept_id: string; operator: string; value: number; unit: string | null }[] }) =>
      r.limits.some((l) => `${l.concept_id}~${l.operator}~${l.value}~${l.unit ?? ""}` === key)).length;
    expect(n).toBeGreaterThan(0);
    expect(screen.getByText(`Showing ${fmt(n)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
    expect(new URLSearchParams(screen.getByTestId("location").textContent!).get("limit")).toBe(key);
    expect(box).toHaveValue("");
    expect(screen.getByRole("button", { name: /Performance status ≤ 1 points.*Eligibility limit/ })).toBeInTheDocument();
  });

  it("free text matches requirement synonyms such as ECOG", async () => {
    renderIndex("?q=ecog");
    const withPs = index.studies.filter((r: { concepts: string[] }) => r.concepts.includes("performance_status")).length;
    const shown = Number((await screen.findByText(/^Showing \d+ of/)).textContent!.match(/\d+/)![0]);
    expect(shown).toBeGreaterThanOrEqual(withPs);
  });

  it("a stale limit param shows the raw key and the empty state", async () => {
    renderIndex("?limit=gone~%3C%3D~9");
    expect(await screen.findByText("No studies match these filters.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /gone~<=~9/ })).toBeInTheDocument();
  });

  it("free text also matches tag and requirement names", async () => {
    const terms = readJson("terms.json").terms as { key: string; label: string }[];
    const row = index.studies.find((r: { terms: string[]; title: string; summary: string | null }) => r.terms.some((k) => {
      const label = terms.find((t) => t.key === k && k.startsWith("tag:"))?.label;
      return label && !`${r.title} ${r.summary ?? ""}`.toLowerCase().includes(label.toLowerCase());
    }));
    const tag = terms.find((t) => t.key.startsWith("tag:") && row.terms.includes(t.key) && !`${row.title} ${row.summary ?? ""}`.toLowerCase().includes(t.label.toLowerCase()))!;
    renderIndex(`?q=${encodeURIComponent(tag.label)}`);
    await screen.findByText(/^Showing/);
    expect(screen.getByRole("link", { name: row.title })).toBeInTheDocument();
  });

  it("says eligibility filters only check the studies AI has structured", async () => {
    renderIndex("?concept=performance_status");
    const enriched = index.studies.filter((r: { enriched: boolean }) => r.enriched).length;
    const note = await screen.findByText(/^Eligibility filters only check/);
    expect(note).toHaveTextContent(`Eligibility filters only check the ${enriched} studies whose eligibility AI has structured`);
    expect(note).toHaveTextContent(`the other ${(index.studies.length - enriched).toLocaleString("en-US")} may also qualify`);
  });

  it("shows no coverage note without an eligibility filter", async () => {
    renderIndex("?q=ecog");
    await screen.findByText(/^Showing/);
    expect(screen.queryByText(/^Eligibility filters only check/)).not.toBeInTheDocument();
  });

  it("splits small cell lung cancer studies from other cancers and labels the others", async () => {
    renderIndex("?set=other");
    const other = index.studies.filter((r: { in_universe: boolean }) => !r.in_universe).length;
    expect(other).toBeGreaterThan(0);
    expect(await screen.findByText(`Showing ${fmt(other)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Other cancers/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByText("Not small cell lung cancer")).toHaveLength(other);
  });

  it("restores filters from the URL", async () => {
    renderIndex("?status=Stopped+early&ai=1");
    const n = index.studies.filter((r: { status_group: string; enriched: boolean }) => r.status_group === "Stopped early" && r.enriched).length;
    expect(await screen.findByText(`Showing ${fmt(n)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Stopped early/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("filters by an eligibility concept from the URL and labels it", async () => {
    renderIndex("?concept=brain_metastases");
    const n = index.studies.filter((r: { concepts: string[] }) => r.concepts.includes("brain_metastases")).length;
    expect(await screen.findByText(`Showing ${fmt(n)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: /^Brain metastases.*remove filter/ }));
    expect(screen.getByText(`Showing ${fmt(index.studies.length)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
  });

  it("filters by a drug term from the URL and labels it", async () => {
    const carbo = terms.terms.find((t: { label: string; kind: string }) => t.kind === "drug" && t.label.toLowerCase() === "carboplatin");
    renderIndex(`?term=${encodeURIComponent(carbo.key)}`);
    const n = index.studies.filter((r: { terms: string[] }) => r.terms.includes(carbo.key)).length;
    expect(n).toBe(carbo.study_count);
    expect(await screen.findByText(`Showing ${fmt(n)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /^carboplatin · Drug.*remove filter/i })).toBeInTheDocument();
  });

  it("filters by sponsor and shows the sponsor's name", async () => {
    renderIndex("?sponsor=swog+cancer+research+network");
    const n = index.studies.filter((r: { sponsor_key: string | null }) => r.sponsor_key === "swog cancer research network").length;
    expect(n).toBeGreaterThan(0);
    expect(await screen.findByText(`Showing ${fmt(n)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^SWOG Cancer Research Network · Sponsor.*remove filter/ })).toBeInTheDocument();
  });

  it("shows an unknown sponsor key as-is with the empty state", async () => {
    renderIndex("/?sponsor=no+such+sponsor");
    expect(await screen.findByText(/no such sponsor/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /reset|clear/i })).toBeInTheDocument();
  });

  it("removing a chip clears its param", async () => {
    renderIndex("?sponsor=swog+cancer+research+network&phase=Phase+3");
    await userEvent.click(await screen.findByRole("button", { name: /SWOG Cancer Research Network/ }));
    expect(screen.getByTestId("location").textContent).toBe("?phase=Phase+3");
  });

  it("shows an unknown term key as-is with the empty state", async () => {
    renderIndex("?term=kw%3Anot-a-real-keyword");
    expect(await screen.findByText("No studies match these filters.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /kw:not-a-real-keyword/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reset filters" })).toBeInTheDocument();
  });

  it("marks enriched rows", async () => {
    renderIndex("?ai=1");
    const rows = await screen.findAllByText("AI summary");
    expect(rows.length).toBe(index.studies.filter((r: { enriched: boolean }) => r.enriched).length);
  });

  it("offers a reset when nothing matches", async () => {
    renderIndex("?q=zzzznotathing");
    expect(await screen.findByText("No studies match these filters.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reset filters" }));
    expect(screen.getByText(`Showing ${fmt(index.studies.length)} of ${fmt(index.studies.length)}`)).toBeInTheDocument();
  });

  it("counts each status and cancer set under the other active filters", async () => {
    renderIndex("?ai=1&status=Recruiting");
    await screen.findByText(/^Showing/);
    const enriched = index.studies.filter((r: { enriched: boolean }) => r.enriched);
    const recruiting = enriched.filter((r: { status_group: string }) => r.status_group === "Recruiting");
    const completed = enriched.filter((r: { status_group: string }) => r.status_group === "Completed").length;
    expect(within(screen.getByRole("button", { name: /^Completed/ })).getByText(String(completed))).toBeInTheDocument();
    const sclc = recruiting.filter((r: { in_universe: boolean }) => r.in_universe).length;
    expect(within(screen.getByRole("button", { name: /^Small cell lung cancer/ })).getByText(String(sclc))).toBeInTheDocument();
  });

  it("filter chips that remove a filter are plain buttons, not toggles", async () => {
    renderIndex("?concept=brain_metastases");
    const chip = await screen.findByRole("button", { name: /Brain metastases.*remove filter/ });
    expect(chip).not.toHaveAttribute("aria-pressed");
  });

  it("loads topics and drugs only when a filter or the search needs them", async () => {
    renderIndex();
    await screen.findByText(/^Showing/);
    const asked = () => vi.mocked(fetch).mock.calls.some(([url]) => String(url).endsWith("terms.json"));
    expect(asked()).toBe(false);
    await userEvent.type(screen.getByRole("combobox", { name: /Search/ }), "c");
    expect(asked()).toBe(true);
  });

  it("has no axe violations", async () => {
    const { container } = renderIndex("?ai=1");
    await screen.findAllByText("AI summary");
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("OverviewPage", () => {
  const index = readJson("index.json");
  const aggregates = readJson("aggregates.json");
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      new Response(JSON.stringify(url.endsWith("index.json") ? index : aggregates), { headers: { "content-type": "application/json" } })));
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows both charts, links back to the list, and has no accessibility violations", async () => {
    const { container } = render(<MemoryRouter><OverviewPage /></MemoryRouter>);
    expect(await screen.findByRole("heading", { level: 1, name: /How small cell lung cancer trials split up/ })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Who the trials are for" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "What the trials test, by start year" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Browse all studies/ })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "how" })).toHaveAttribute("href", "/data-processing?section=setting");
    expect(document.title).toMatch(/^Overview · /);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("states the question each chart answers", async () => {
    render(<MemoryRouter><OverviewPage /></MemoryRouter>);
    const who = await screen.findByRole("region", { name: "Who the trials are for" });
    expect(within(who).getByText(/^Question:/).parentElement).toHaveTextContent(
      "Question: Which patients do these trials enroll: limited or extensive stage, first treatment or after a relapse?");
    const what = screen.getByRole("region", { name: "What the trials test, by start year" });
    expect(within(what).getByText(/^Question:/).parentElement).toHaveTextContent(
      "Question: Which kinds of treatment are trials testing, and how has that changed over time?");
  });
});

describe("DataProcessing", () => {
  it("puts the derived-fields table in its own keyboard-scrollable box, so narrow screens don't scroll sideways", () => {
    render(<MemoryRouter initialEntries={["/data-processing"]}><Routes><Route path="/data-processing" element={<DataProcessing />} /></Routes></MemoryRouter>);
    const box = screen.getByRole("region", { name: "Fields this site adds" });
    expect(box).toHaveAttribute("tabindex", "0");
    expect(box.querySelector("table.derived")).not.toBeNull();
  });
  it("scrolls to the requested section", async () => {
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 404 })));
    render(
      <MemoryRouter initialEntries={["/data-processing?section=ai-summaries"]}>
        <Routes>
          <Route path="/data-processing" element={<DataProcessing />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByRole("heading", { name: "How AI summaries are made" })).toBeInTheDocument();
    expect(scroll).toHaveBeenCalledTimes(1);
    vi.unstubAllGlobals();
  });
  it("explains stage, line and drug class, and the Overview page links to it", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 404 })));
    render(<MemoryRouter initialEntries={["/data-processing?section=setting"]}><DataProcessing /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "Stage, line of treatment and drug class" })).toHaveAttribute("id", "setting");
    expect(screen.getByText(/quote from the record/)).toBeInTheDocument();
    expect(screen.getByText(/WHO drug classification/)).toBeInTheDocument();
    expect(screen.getByText(/stems drug names are built from/)).toBeInTheDocument(); // most trial drugs have no WHO code
    vi.unstubAllGlobals();
  });
});
