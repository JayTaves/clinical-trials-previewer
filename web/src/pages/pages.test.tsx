import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { axe } from "vitest-axe";
import { processed, rawFixture, readJson } from "../test/fixtures";
import { IndexPage } from "./IndexPage";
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

  it("has no axe violations for a live study, and says it is live", async () => {
    const study = rawFixture("NCT07853703");
    const { container } = render(
      <MemoryRouter>
        <StudyView processed={{ study, enrichment: null, terms: [], related: [], enrollment_bucket: null }} live />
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
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      const body = url.endsWith("index.json") ? index : url.endsWith("concepts.json") ? concepts : aggregates;
      return new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it("narrows the list with filters and keeps them in the URL", async () => {
    renderIndex();
    expect(await screen.findByText(`Showing ${index.studies.length} of ${index.studies.length}`)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Phase 3/ }));
    const phase3 = index.studies.filter((r: { phase_label: string }) => r.phase_label === "Phase 3").length;
    expect(screen.getByText(`Showing ${phase3} of ${index.studies.length}`)).toBeInTheDocument();
    expect(screen.getByTestId("location").textContent).toBe("?phase=Phase+3");
  });

  it("restores filters from the URL", async () => {
    renderIndex("?status=Stopped+early&ai=1");
    const n = index.studies.filter((r: { status_group: string; enriched: boolean }) => r.status_group === "Stopped early" && r.enriched).length;
    expect(await screen.findByText(`Showing ${n} of ${index.studies.length}`)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Stopped early/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("filters by an eligibility concept from the URL and labels it", async () => {
    renderIndex("?concept=brain_metastases");
    const n = index.studies.filter((r: { concepts: string[] }) => r.concepts.includes("brain_metastases")).length;
    expect(await screen.findByText(`Showing ${n} of ${index.studies.length}`)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Brain metastases/ })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: /Brain metastases/ }));
    expect(screen.getByText(`Showing ${index.studies.length} of ${index.studies.length}`)).toBeInTheDocument();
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
    expect(screen.getByText(`Showing ${index.studies.length} of ${index.studies.length}`)).toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = renderIndex("?ai=1");
    await screen.findAllByText("AI summary");
    expect(await axe(container)).toHaveNoViolations();
  });
});
