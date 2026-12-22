import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { crit as baseCrit, link, processed, rawFixture } from "../test/fixtures";
import { AiLabel } from "./AiLabel";
import { AiSummary } from "./AiSummary";
import { HelpTip } from "./HelpTip";
import { StudySidebar } from "./StudySidebar";
import { Eligibility } from "./Eligibility";
import { Footer } from "./Footer";
import { PhaseTrack } from "./PhaseTrack";
import { SizeBuckets } from "./SizeBuckets";
import { StatusTimeline } from "./StatusTimeline";
import { InterventionList } from "./InterventionList";
import { TopicsTable } from "./TopicsTable";
import { RelatedColumns } from "./RelatedColumns";
import type { AiEligibility, DisplayCriterion, PhaseInfo, Term } from "../data/types";
import { PhaseFilter } from "./PhaseFilter";
import { SearchBox } from "./SearchBox";
import type { Suggestion } from "../data/search";
import { useState } from "react";

const withRouter = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("PhaseTrack", () => {
  const filled = (c: HTMLElement) => [...c.querySelectorAll('[data-filled="true"]')].map((g) => g.getAttribute("data-step"));

  it("fills both squares for Phase 1/2", () => {
    const { container } = render(<PhaseTrack phase={rawFixture("NCT06590857").phase} />);
    expect(screen.getByRole("img", { name: "Phase 1/2" })).toBeInTheDocument();
    expect(filled(container)).toEqual(["PHASE1", "PHASE2"]);
    expect(container.querySelectorAll("rect.phase-square")).toHaveLength(5);
  });

  it("fills only Early 1 for EARLY_PHASE1", () => {
    const phase: PhaseInfo = { phases: ["EARLY_PHASE1"], label: "Early Phase 1", rank: 0, missing: null };
    const { container } = render(<PhaseTrack phase={phase} />);
    expect(filled(container)).toEqual(["EARLY_PHASE1"]);
  });

  it('shows "Not phased" with no squares for NA', () => {
    const { container } = render(<PhaseTrack phase={rawFixture("NCT07853703").phase} />);
    expect(screen.getByText("Not phased")).toBeInTheDocument();
    expect(container.querySelectorAll("rect.phase-square")).toHaveLength(0);
  });
});

describe("StatusTimeline", () => {
  const today = new Date(2026, 11, 21);
  const study = (dates: Record<string, { value: string; type: "ACTUAL" | "ESTIMATED"; precision: "day" | "month" } | null>) => {
    const s = rawFixture("NCT07760649");
    return { ...s, status: { ...s.status, overall: "RECRUITING" }, dates: { ...s.dates, start: null, primary_completion: null, completion: null, ...dates } };
  };
  const items = (c: HTMLElement) => [...c.querySelectorAll("ol.vtimeline > li")].map((li) => li.querySelector(".vt-label")?.textContent);

  it("places Today between past and future points", () => {
    const s = study({ start: { value: "2024-01", type: "ACTUAL", precision: "month" }, completion: { value: "2027-06", type: "ESTIMATED", precision: "month" } });
    const { container } = render(<StatusTimeline study={s} today={today} />);
    expect(items(container)).toEqual(["Started", "Today", "Study completion"]);
  });

  it("treats month precision as the 1st and puts same-day dates before Today", () => {
    const s = study({
      start: { value: "2026-12", type: "ACTUAL", precision: "month" },
      primary_completion: { value: "2026-12-21", type: "ESTIMATED", precision: "day" },
      completion: { value: "2026-12-22", type: "ESTIMATED", precision: "day" },
    });
    const { container } = render(<StatusTimeline study={s} today={today} />);
    expect(items(container)).toEqual(["Started", "Primary completion", "Today", "Study completion"]);
  });

  it("the today marker reads Today only, keeping the date for screen readers", () => {
    const s = study({ start: { value: "2024-01", type: "ACTUAL", precision: "month" } });
    const { container } = render(<StatusTimeline study={s} today={today} />);
    const marker = container.querySelector(".timeline-today")!;
    expect(marker.textContent).toBe("Today");
    expect(marker.getAttribute("aria-label")).toMatch(/^Today, .*2026/);
  });

  it("places Today by the local date, so a US evening isn't already tomorrow", () => {
    vi.stubEnv("TZ", "America/Los_Angeles");
    const evening = new Date("2026-12-22T04:00:00Z"); // 8 pm on Dec 21 in California
    const s = study({ completion: { value: "2026-12-22", type: "ESTIMATED", precision: "day" } });
    const { container } = render(<StatusTimeline study={s} today={evening} />);
    expect(items(container)).toEqual(["Today", "Study completion"]);
    expect(container.querySelector(".timeline-today")!.getAttribute("aria-label")).toMatch(/21/);
    vi.unstubAllEnvs();
  });

  it("shows no Today marker without dates", () => {
    const { container } = render(<StatusTimeline study={study({})} today={today} />);
    expect(container.querySelector(".timeline-today")).toBeNull();
    expect(screen.getByText("No dates are registered for this study.")).toBeInTheDocument();
  });

  it("dashes estimated segments and says so in text", () => {
    const { container } = render(<StatusTimeline study={rawFixture("NCT07760649")} today={today} />);
    expect(container.querySelector(".vt-point.estimated")).not.toBeNull();
    expect(screen.getAllByText("(estimated)").length).toBeGreaterThan(0);
    expect(screen.getByText("Starts")).toBeInTheDocument();
  });

  it("shows a stopped marker and the reason for a terminated study", () => {
    const { container } = render(<StatusTimeline study={rawFixture("NCT06421636")} today={today} />);
    expect(container.querySelector(".vt-point.stopped")).not.toBeNull();
    expect(screen.getByText(/Sponsor Decision/)).toBeInTheDocument();
  });
});

describe("SizeBuckets", () => {
  const buckets = [
    { label: "Small (0–28)", min: 0, max: 28, count: 303 },
    { label: "Medium (29–59)", min: 29, max: 59, count: 288 },
    { label: "Large (60–166)", min: 60, max: 166, count: 293 },
    { label: "Very large (167+)", min: 167, max: null, count: 293 },
  ];
  const visible = (el: HTMLElement) => {
    const clone = el.cloneNode(true) as HTMLElement;
    clone.querySelectorAll(".visually-hidden").forEach((n) => n.remove());
    return clone.textContent ?? "";
  };

  it("heads the box with the count, one row per bucket, ranges only", () => {
    const { container } = render(<SizeBuckets enrollment={{ count: 563, type: "ACTUAL", missing: null }} bucket="Very large (167+)" buckets={buckets} help="" />);
    expect(screen.getByRole("heading", { level: 3, name: "563 participants" })).toBeInTheDocument();
    expect(screen.getByText("Actual")).toBeInTheDocument();
    const rows = screen.getAllByRole("listitem");
    expect(rows.map((li) => li.querySelectorAll("svg.meeple").length)).toEqual([1, 2, 3, 4]);
    expect(visible(container)).toContain("0–28");
    expect(visible(container)).toContain("167+");
    expect(visible(container)).not.toMatch(/Small|Medium|Large/);
    expect(rows[0]).toHaveTextContent("Small");
    expect(rows[3]).toHaveAttribute("aria-current", "true");
  });

  it('with no enrollment the heading reads "Size not stated" and no row is current', () => {
    render(<SizeBuckets enrollment={{ count: null, type: null, missing: "not_reported" }} bucket={null} buckets={buckets} help="" />);
    expect(screen.getByRole("heading", { level: 3, name: "Size not stated" })).toBeInTheDocument();
    expect(screen.getAllByRole("listitem").some((li) => li.getAttribute("aria-current") === "true")).toBe(false);
  });
});

describe("AiSummary", () => {
  const summary = processed("NCT06211036").enrichment!.summary!;
  const registry = "The registry's own brief summary.";

  it("shows the AI summary first, with one View original button", () => {
    withRouter(<AiSummary summary={summary} registrySummary={registry} />);
    expect(screen.getByRole("button", { name: "View original" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText(summary.text)).toBeInTheDocument();
    expect(screen.queryByText(registry)).not.toBeInTheDocument();
  });

  it("swaps to the registry summary and back", async () => {
    withRouter(<AiSummary summary={summary} registrySummary={registry} />);
    await userEvent.click(screen.getByRole("button", { name: "View original" }));
    expect(screen.getByText(registry)).toBeInTheDocument();
    expect(screen.queryByText(summary.text)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "View AI summary" }));
    expect(screen.getByText(summary.text)).toBeInTheDocument();
  });

  it("the AI label links to the methods section", () => {
    withRouter(<AiSummary summary={summary} registrySummary={registry} />);
    const link = screen.getByRole("link", { name: /AI-generated/ });
    expect(link.getAttribute("href")).toMatch(/\/data-processing\?section=ai-summaries$/);
    expect(link).toHaveAccessibleDescription(new RegExp(summary.provenance.model));
    expect(screen.queryByRole("button", { name: "About this AI summary" })).toBeNull();
    expect(screen.queryByRole("link", { name: "How AI summaries are made" })).toBeNull();
  });

  it("shows only the registry summary, with no button, when there's no AI summary", () => {
    withRouter(<AiSummary summary={null} registrySummary={registry} />);
    expect(screen.getByText(registry)).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("renders nothing when there's no summary at all", () => {
    const { container } = withRouter(<AiSummary summary={null} registrySummary={null} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("Eligibility", () => {
  const renderE = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);
  const crit = (over: Partial<DisplayCriterion>) =>
    baseCrit({ section: "exclusion", effect: "excluded", concept: "brain metastases", ...over });
  const real = processed("NCT06211036");
  const study = real.study;
  /** Synthetic AI output: only the criteria given, no cohorts, every line under a heading. */
  const aiOf = (criteria: DisplayCriterion[], over: Partial<AiEligibility> = {}): AiEligibility =>
    ({ ...real.enrichment!.eligibility!, cohort_count: 0, unsectioned_lines: [], criteria, ...over });
  const rowsOf = (c: HTMLElement) => [...c.querySelectorAll("ul.criteria-list > li")] as HTMLElement[];
  const visible = (el: HTMLElement) => {
    const clone = el.cloneNode(true) as HTMLElement;
    clone.querySelectorAll(".visually-hidden, [hidden]").forEach((n) => n.remove());
    return (clone.textContent ?? "").replace(/\s+/g, " ").trim();
  };
  const group = (name: RegExp) => screen.getByText(name, { selector: "summary" }).closest("details")!;

  it("renders a cached study's criteria, and Expand all opens every group", async () => {
    const { container } = renderE(<Eligibility study={study} ai={real.enrichment!.eligibility} />);
    expect(container.querySelectorAll("details.crit-group").length).toBeGreaterThan(2);
    await userEvent.click(screen.getByRole("button", { name: "Expand all" }));
    expect([...container.querySelectorAll("details.crit-group")].every((d) => d.hasAttribute("open"))).toBe(true);
    expect(screen.getByRole("button", { name: "Collapse all" })).toBeInTheDocument();
  });

  it("opens one-row groups and folds bigger ones, with row counts", () => {
    renderE(<Eligibility study={study} ai={aiOf([
      crit({ type: "condition", concept: "hepatitis B" }),
      crit({ lines: [1] }),
      crit({ lines: [2], concept: "heart failure" }),
    ])} />);
    expect(group(/^Condition · 1$/)).toHaveAttribute("open");
    expect(group(/^Other health conditions · 2$/)).not.toHaveAttribute("open");
  });

  it("has no column headers: each requirement is one row with its limit inline", () => {
    const { container } = renderE(<Eligibility study={study} ai={aiOf([crit({ effect: "required", section: "inclusion", type: "lab_threshold", concept: "absolute neutrophil count", operator: ">=", value: 1.5, unit: "x10^9/L" })])} />);
    expect(screen.getByText("Lab values · 1")).toBeInTheDocument();
    expect(screen.queryAllByRole("columnheader")).toHaveLength(0);
    expect(rowsOf(container).map(visible)).toEqual(["Absolute neutrophil count ≥ 1.5 x10^9/L"]);
  });

  it("shows timing only on rows that have it", () => {
    const { container } = renderE(<Eligibility study={study} ai={aiOf([crit({ time_window: "within 6 months" }), crit({ concept: "hepatitis B", lines: [1] })])} />);
    expect(rowsOf(container).map(visible).sort()).toEqual(["Brain metastases · within 6 months", "Hepatitis B"]);
  });

  it("shows qualifiers in the requirement text", () => {
    const { container } = renderE(<Eligibility study={study} ai={aiOf([crit({ qualifiers: ["history", "requiring_treatment"] })])} />);
    expect(rowsOf(container).map(visible)).toEqual(["History of brain metastases requiring treatment"]);
  });

  it("makes the requirement itself the link when it repeats the concept's name", () => {
    const concepts = new Map([
      ["brain_metastases", { id: "brain_metastases", label: "Brain metastases", definition: "d", types: ["comorbidity"], study_count: 21, synonyms: [] }],
      ["performance_status", { id: "performance_status", label: "Performance status", definition: "d", types: ["performance_status"], study_count: 60, synonyms: [] }],
    ]);
    const { container } = renderE(<Eligibility study={study} concepts={concepts} ai={aiOf([
      crit({ qualifiers: ["untreated"], concept_ids: ["brain_metastases"] }),
      crit({ lines: [1], effect: "required", section: "inclusion", type: "performance_status", concept: "ECOG performance status", concept_ids: ["performance_status"], operator: "<=", value: 1, unit: "points" }),
    ])} />);
    expect(screen.getByRole("link", { name: /^Untreated brain metastases\s*·\s*21 studies$/ })).toHaveAttribute("href", "/?concept=brain_metastases");
    expect(screen.getByRole("link", { name: /^ECOG performance status\s*·\s*60 studies$/ })).toHaveAttribute("href", "/?concept=performance_status");
    expect(screen.getAllByRole("link")).toHaveLength(2);
    expect(rowsOf(container).map(visible)).toContain("ECOG performance status ≤ 1 points 59 other studies");
  });

  it("says how many other studies share a requirement, and nothing when none do", () => {
    const concepts = new Map([
      ["brain_metastases", { id: "brain_metastases", label: "Brain metastases", definition: "d", types: ["comorbidity"], study_count: 21, synonyms: [] }],
      ["hepatitis_b", { id: "hepatitis_b", label: "Hepatitis B", definition: "d", types: ["comorbidity"], study_count: 1, synonyms: [] }],
    ]);
    const { container } = renderE(<Eligibility study={study} concepts={concepts} ai={aiOf([
      crit({ concept_ids: ["brain_metastases"] }),
      crit({ lines: [1], concept: "hepatitis B", concept_ids: ["hepatitis_b"] }),
    ])} />);
    expect(rowsOf(container).map(visible).sort()).toEqual(["Brain metastases 20 other studies", "Hepatitis B"]);
  });

  it("keeps a separate link when the requirement names something narrower", () => {
    const concepts = new Map([["anthracycline", { id: "anthracycline", label: "Anthracycline", definition: "d", types: ["prior_therapy"], study_count: 1, synonyms: [] }]]);
    const { container } = renderE(<Eligibility study={study} concepts={concepts} ai={aiOf([crit({ type: "prior_therapy", concept: "doxorubicin cumulative dose", concept_ids: ["anthracycline"], operator: ">=", value: 500, unit: "mg/m2" })])} />);
    expect(rowsOf(container).map(visible)).toEqual(["Doxorubicin cumulative dose ≥ 500 mg/m2 Anthracycline"]);
    expect(screen.getByRole("link", { name: /^Anthracycline/ })).toHaveAttribute("href", "/?concept=anthracycline");
  });

  it("shows either/or alternatives as one row", () => {
    const { container } = renderE(<Eligibility study={study} ai={aiOf([
      crit({ effect: "required", section: "inclusion", type: "performance_status", concept: "ECOG 0-1", any_of_group: 4 }),
      crit({ effect: "required", section: "inclusion", type: "performance_status", concept: "Karnofsky ≥ 70", lines: [1], any_of_group: 4 }),
    ])} />);
    expect(rowsOf(container).map(visible)).toEqual(["Any one of: ECOG 0-1 or Karnofsky ≥ 70"]);
  });

  it("a row's AI star opens that row's registry wording, and only that row's", async () => {
    const { container } = renderE(<Eligibility study={study} ai={aiOf([
      crit({ source_text: "Known brain metastases" }),
      crit({ lines: [1], type: "performance_status", concept: "ECOG", source_text: "ECOG 0-1", any_of_group: 4 }),
      crit({ lines: [2], type: "performance_status", concept: "Karnofsky", source_text: "KPS >= 70", any_of_group: 4 }),
    ])} />);
    const row = rowsOf(container).find((li) => li.textContent!.includes("Any one of"))!;
    const star = within(row).getByRole("button", { name: "Registry wording" });
    expect(star).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(star);
    expect(star).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("ECOG 0-1")).toBeInTheDocument();
    expect(screen.getByText("KPS >= 70")).toBeInTheDocument();
    expect(screen.queryByText("Known brain metastases")).not.toBeInTheDocument();
    await userEvent.click(star);
    expect(screen.queryByText("ECOG 0-1")).not.toBeInTheDocument();
  });

  it("one toggle shows the registry wording in every section, logistics included", async () => {
    renderE(<Eligibility study={study} ai={aiOf([
      crit({ source_text: "Known untreated brain metastases" }),
      crit({ lines: [1], effect: "required", section: "inclusion", type: "condition", concept: "SCLC", source_text: "Histologic SCLC" }),
      crit({ lines: [2], effect: "required", section: "inclusion", type: "consent", concept: "consent", source_text: "Signed consent" }),
    ])} />); // one-row groups start open
    const quotes = ["Known untreated brain metastases", "Histologic SCLC", "Signed consent"];
    for (const q of quotes) expect(screen.queryByText(q)).not.toBeInTheDocument();
    const toggle = screen.getByRole("button", { name: "Show registry wording" });
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    for (const q of quotes) expect(screen.getByText(q)).toBeInTheDocument();
    for (const star of screen.getAllByRole("button", { name: "Registry wording" })) expect(star).toHaveAttribute("aria-expanded", "true");
  });

  it("says so, with no Expand all, when no criteria are left to show", () => {
    const withAge = { ...study, eligibility: { ...study.eligibility, minimum_age: { raw: "18 Years", years: 18 } } };
    for (const criteria of [[], [crit({ type: "age", operator: ">=", value: 18 })]]) {
      const { unmount } = renderE(<Eligibility study={withAge} ai={aiOf(criteria)} />);
      expect(screen.getByText("No other criteria are listed.")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Expand all" })).not.toBeInTheDocument();
      unmount();
    }
  });

  it("names cohorts only on rows that apply to some of them", () => {
    const { container } = renderE(<Eligibility study={study} ai={aiOf([
      crit({ cohorts: ["A", "B", "C"] }),
      crit({ lines: [1], concept: "hepatitis B", cohorts: ["B"] }),
      crit({ lines: [2], concept: "heart failure", cohorts: ["C"], applies_to: "other" }),
    ], { cohort_count: 3 })} />);
    expect(rowsOf(container).map(visible).sort()).toEqual(["Brain metastases", "Heart failure · C", "Hepatitis B · B"]);
  });

  it("puts consent and logistics last, folded", () => {
    renderE(<Eligibility study={study} ai={aiOf([
      crit({ type: "consent", concept: "consent" }),
      crit({ lines: [1] }),
      crit({ lines: [2], type: "administrative", concept: "follow-up visits" }),
    ])} />);
    const summaries = screen.getAllByText(/ · \d+$/, { selector: "summary" });
    expect(summaries.at(-1)).toHaveTextContent(/^Consent and study logistics · 2$/);
    expect(group(/^Consent and study logistics/)).not.toHaveAttribute("open");
  });

  it("groups by effect, so an inclusion 'No X' reads as X under Who can't join", () => {
    renderE(<Eligibility study={study} ai={aiOf([crit({ section: "inclusion" })])} />);
    const cant = screen.getByRole("region", { name: "Who can't join" });
    expect(within(cant).getByText("Brain metastases")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Who can join" })).toBeNull();
  });

  it("says how many criteria sat under no heading in the registry", () => {
    renderE(<Eligibility study={study} ai={aiOf([crit({ lines: [3] }), crit({ lines: [4], concept: "hepatitis B" })], { unsectioned_lines: [3] })} />);
    expect(screen.getByText(/^1 criterion had no inclusion or exclusion heading/)).toBeInTheDocument();
  });

  it("falls back to the registry text without enrichment", () => {
    renderE(<Eligibility study={rawFixture("NCT07853703")} ai={null} />);
    expect(screen.getByText(/Structured criteria aren't available/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Expand all" })).not.toBeInTheDocument();
  });
});

describe("Footer", () => {
  it("renders the attribution with the data timestamp", () => {
    withRouter(<Footer dataTimestamp="2026-12-18T10:00:05" />);
    expect(screen.getByText(/U.S. National Library of Medicine, as of Dec 18, 2026/)).toBeInTheDocument();
    expect(screen.getByText(/Not affiliated with or endorsed by NLM or NIH/)).toBeInTheDocument();
  });
});

describe("HelpTip", () => {
  it("opens on click and closes on Escape, returning focus", async () => {
    render(<HelpTip label="phases"><p>Phases explained</p></HelpTip>);
    const button = screen.getByRole("button", { name: "About phases" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Phases explained")).toBeVisible();
    await userEvent.keyboard("{Escape}");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Phases explained")).not.toBeInTheDocument();
    expect(button).toHaveFocus();
  });

  it("closes on outside click", async () => {
    render(<div><p>outside</p><HelpTip label="size"><p>Size explained</p></HelpTip></div>);
    await userEvent.click(screen.getByRole("button", { name: "About size" }));
    await userEvent.click(screen.getByText("outside"));
    expect(screen.queryByText("Size explained")).not.toBeInTheDocument();
  });
});

describe("HelpTip focus", () => {
  const two = () => render(<div><HelpTip label="a"><p>A explained</p></HelpTip><HelpTip label="b"><p>B explained</p></HelpTip></div>);

  it("closes when focus leaves it", async () => {
    two();
    await userEvent.click(screen.getByRole("button", { name: "About a" }));
    await userEvent.tab();
    expect(screen.getByRole("button", { name: "About b" })).toHaveFocus();
    expect(screen.queryByText("A explained")).not.toBeInTheDocument();
  });

  it("stays open while focus moves inside it", async () => {
    two();
    await userEvent.click(screen.getByRole("button", { name: "About a" }));
    await userEvent.click(screen.getByText("A explained"));
    expect(screen.getByText("A explained")).toBeInTheDocument();
  });

  it("opening one closes the other, even when activated without a pointer press or focus move", async () => {
    two();
    await userEvent.click(screen.getByRole("button", { name: "About a" }));
    fireEvent.click(screen.getByRole("button", { name: "About b" })); // as assistive tech can
    expect(screen.queryByText("A explained")).not.toBeInTheDocument();
    expect(screen.getByText("B explained")).toBeInTheDocument();
  });
});

describe("AiLabel", () => {
  it("hides the icon from screen readers", () => {
    const { container } = render(<AiLabel />);
    expect(screen.getByText("AI-generated")).toBeInTheDocument();
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });
});

describe("StudySidebar", () => {
  const today = new Date(2026, 11, 21);
  it("links the sponsor to its studies", () => {
    const p = processed("NCT04155034");
    render(<MemoryRouter><StudySidebar processed={p} buckets={[]} today={today} /></MemoryRouter>);
    const link = screen.getByRole("link", { name: /SWOG Cancer Research Network/ });
    expect(link.getAttribute("href")).toContain("?sponsor=swog+cancer+research+network");
    expect(screen.getByText(`${p.sponsor_study_count} studies on this site`)).toBeInTheDocument();
    for (const h of ["Phase", "Timeline", "Who runs it", "Design"]) expect(screen.getByRole("heading", { name: h })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Size" })).toBeNull();
    expect(screen.getByRole("heading", { name: /participants$/ })).toBeInTheDocument();
  });

  it("lists only the design facts the registry gives", () => {
    const p = processed("NCT04155034");
    const study = { ...p.study, design: { ...p.study.design, primary_purpose: "TREATMENT", allocation: null, masking: "NONE", observational_model: null } };
    render(<MemoryRouter><StudySidebar processed={{ ...p, study }} buckets={[]} today={today} /></MemoryRouter>);
    const terms = within(screen.getByRole("region", { name: "Design" })).getAllByRole("term").map((t) => t.textContent);
    expect(terms).toEqual(["Type", "Purpose", "Masking"]);
  });

  it("renders for a live study", () => {
    const study = rawFixture("NCT06590857");
    const p = { study, enrichment: null, terms: [], related: [], enrollment_bucket: null, sponsor_study_count: 0, in_universe: true, drug_classes: [] };
    render(<MemoryRouter><StudySidebar processed={p} buckets={[]} today={today} /></MemoryRouter>);
    expect(screen.queryByText(/studies on this site/)).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Who runs it" })).toBeInTheDocument();
  });
});

describe("TopicsTable", () => {
  const term = (over: Partial<Term>): Term => ({
    key: "mesh:D1", label: "Brain Neoplasms", kind: "condition", sources: ["mesh"], evidence: null, intervention: null, other_count: 0, ...over,
  });
  const rows = (c: HTMLElement) => [...c.querySelectorAll("tbody tr")];

  it("puts the tag quote in italics and names other sources", () => {
    const { container } = withRouter(<TopicsTable terms={[
      term({ key: "tag:x", label: "Extensive-stage disease", kind: "tag", sources: ["tag"], evidence: "extensive stage SCLC" }),
      term({}),
      term({ key: "kw:pci", label: "PCI", kind: "keyword", sources: ["keyword"] }),
    ]} />);
    const [kw, mesh, tag] = rows(container);
    expect(mesh).toHaveTextContent("Registry MeSH term");
    expect(tag.querySelector("em")).toHaveTextContent("extensive stage SCLC");
    expect(kw).toHaveTextContent("Keyword listed by the sponsor");
  });

  it("says a tag implied by a listed treatment follows from it, without the AI label", () => {
    const { container } = withRouter(<TopicsTable terms={[
      term({ key: "tag:dll3", label: "DLL3 target", kind: "tag", sources: ["treatment"], evidence: "Tarlatamab" }),
    ]} />);
    const [row] = rows(container);
    expect(row).toHaveTextContent("From the listed treatment “Tarlatamab”");
    expect(row).not.toHaveTextContent("AI tag");
  });

  it("lists every source of a merged row", () => {
    const { container } = withRouter(<TopicsTable terms={[term({ sources: ["mesh", "keyword"] })]} />);
    expect(rows(container)[0]).toHaveTextContent(/Registry MeSH term.*Keyword listed by the sponsor/);
  });

  it("links other studies to the filtered list, or says none", () => {
    withRouter(<TopicsTable terms={[term({ other_count: 3 }), term({ key: "kw:a", label: "A", kind: "keyword", sources: ["keyword"] })]} />);
    expect(screen.getByRole("link", { name: "3 other studies" }).getAttribute("href")).toBe("/?term=mesh%3AD1");
    expect(screen.getByText("No others")).toHaveAttribute("title", "No other study on this site has this topic");
  });

  it("keeps each other-studies count on one line", () => {
    const { container } = withRouter(<TopicsTable terms={[term({ other_count: 37 })]} />);
    for (const cell of container.querySelectorAll("table.topics tr > :last-child")) expect(cell).toHaveClass("count");
  });

  it('collapses more than 10 topics behind "Show all N topics"', () => {
    const many = Array.from({ length: 12 }, (_, i) => term({ key: `kw:${i}`, label: `Keyword ${String(i).padStart(2, "0")}`, kind: "keyword", sources: ["keyword"] }));
    const { container } = withRouter(<TopicsTable terms={many} />);
    expect(screen.getByText("Show all 12 topics")).toBeInTheDocument();
    expect(container.querySelector("details")).not.toHaveAttribute("open");
    expect(rows(container)).toHaveLength(12);
  });

  it("orders sponsor keywords, then MeSH terms, then tags", () => {
    const { container } = withRouter(<TopicsTable terms={[
      term({ key: "tag:t", label: "A tag", kind: "tag", sources: ["tag"] }),
      term({ key: "tag:d", label: "DLL3 target", kind: "tag", sources: ["treatment"], evidence: "Tarlatamab" }),
      term({}),
      term({ key: "kw:z", label: "Zeta keyword", kind: "keyword", sources: ["keyword"] }),
      term({ key: "mesh:D2", label: "Merged term", kind: "condition", sources: ["mesh", "keyword"] }),
    ]} />);
    expect(rows(container).map((r) => r.querySelector("th")!.textContent!.replace(/AI tag/, "").trim()))
      .toEqual(["Merged term", "Zeta keyword", "Brain Neoplasms", "A tag", "DLL3 target"]);
  });

  it("AI tags show the sparkle only", () => {
    const { container } = withRouter(<TopicsTable terms={[term({ key: "tag:t", label: "A tag", kind: "tag", sources: ["tag"] })]} />);
    const th = rows(container)[0].querySelector("th")!;
    expect(th.querySelector(".visually-hidden")).toHaveTextContent("AI tag");
    expect(th.querySelector("svg.sparkle")).not.toBeNull();
    expect(th).toHaveTextContent(/A tag\s*AI tag$/);
  });

  it("says when there are no topics", () => {
    withRouter(<TopicsTable terms={[]} />);
    expect(screen.getByText("No topics beyond small cell lung cancer itself.")).toBeInTheDocument();
  });

  it("leaves drugs out", () => {
    const { container } = withRouter(<TopicsTable terms={[term({ key: "drug:rxcui:1", label: "carboplatin", kind: "drug", sources: [], intervention: "carboplatin" })]} />);
    expect(rows(container)).toHaveLength(0);
  });
});

describe("InterventionList", () => {
  it("links drug interventions to other studies", () => {
    const interventions = [
      { type: "DRUG", name: "Carboplatin", other_names: [] },
      { type: "RADIATION", name: "PCI", other_names: [] },
    ];
    const terms: Term[] = [{ key: "drug:rxcui:40048", label: "Carboplatin", kind: "drug", sources: [], evidence: null, intervention: "Carboplatin", other_count: 19 }];
    withRouter(<InterventionList interventions={interventions} terms={terms} />);
    expect(screen.getByRole("link", { name: "19 other studies" }).getAttribute("href")).toBe("/?term=drug%3Arxcui%3A40048");
    expect(screen.getByText("PCI")).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(1);
  });

  it("lists an intervention the registry repeats without a key clash", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const twice = [{ type: "DRUG", name: "Placebo", other_names: [] }, { type: "DRUG", name: "Placebo", other_names: [] }];
    withRouter(<InterventionList interventions={twice} terms={[]} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(error).not.toHaveBeenCalled();
    error.mockRestore();
  });

  it("says when there are none", () => {
    withRouter(<InterventionList interventions={[]} terms={[]} />);
    expect(screen.getByText("No interventions listed.")).toBeInTheDocument();
    expect(screen.queryByRole("list")).toBeNull();
  });
});

describe("RelatedColumns", () => {
  it("heads the columns Earlier stage and Further along, linking each study", () => {
    withRouter(<RelatedColumns related={[link("NCT00000001", "earlier_stage"), link("NCT00000002", "further_along")]} />);
    expect(screen.getByRole("heading", { name: "Earlier stage" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Further along" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Study NCT00000001" })).toHaveAttribute("href", "/study/NCT00000001");
  });

  it("shows at most two reasons per study", () => {
    const reasons = ["Both involve a", "Both involve b", "Both involve c"];
    withRouter(<RelatedColumns related={reasons.map((r, i) => link("NCT00000001", "earlier_stage", { relation: "shared_term", reason: r, term: `t${i}` }))} />);
    expect(screen.getByText(/ · Both involve a; Both involve b; and 1 more$/)).toBeInTheDocument(); // after phase · status
  });

  it("says when a column is empty", () => {
    withRouter(<RelatedColumns related={[link("NCT00000002", "further_along")]} />);
    expect(screen.getByText("No earlier-stage studies on this site are related.")).toBeInTheDocument();
  });

  it("lists not-comparable studies in a disclosure", () => {
    withRouter(<RelatedColumns related={[link("NCT00000003", "other")]} />);
    expect(screen.getByText("More related studies (1)")).toBeInTheDocument();
  });
});

describe("PhaseFilter", () => {
  const counts = { any: 291, early1: 2, "1": 60, "2": 105, "3": 40, "4": 3, none: 80 };

  it("is a group of 7 toggle squares with counts in their names", () => {
    render(<PhaseFilter counts={counts} selected={["1", "3"]} onToggle={() => undefined} onClear={() => undefined} />);
    expect(screen.getByRole("group", { name: "Phase" })).toBeInTheDocument();
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(7);
    expect(buttons.map((b) => b.getAttribute("aria-label")))
      .toEqual(["Any, 291 studies (any phase)", "E1, 2 studies (Early Phase 1)", "1, 60 studies (Phase 1)", "2, 105 studies (Phase 2)",
        "3, 40 studies (Phase 3)", "4, 3 studies (Phase 4)", "No phase, 80 studies"]);
    expect(buttons.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.getAttribute("aria-label")))
      .toEqual(["1, 60 studies (Phase 1)", "3, 40 studies (Phase 3)"]);
  });

  it("each square's spoken name starts with its visible text, so voice control can say what it sees", () => {
    render(<PhaseFilter counts={{ ...counts, any: 1239 }} selected={[]} onToggle={() => undefined} onClear={() => undefined} />);
    for (const b of screen.getAllByRole("button")) {
      const visible = b.textContent!; // what a voice-control user reads off the square, as one string
      const words = (t: string) => t.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
      expect(words(b.getAttribute("aria-label")!).slice(0, words(visible).length)).toEqual(words(visible));
    }
  });

  it("Any is pressed when nothing is selected, and clears the selection", async () => {
    const onClear = vi.fn();
    render(<PhaseFilter counts={counts} selected={[]} onToggle={() => undefined} onClear={onClear} />);
    const any = screen.getByRole("button", { name: /^Any,/ });
    expect(any).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(any);
    expect(onClear).toHaveBeenCalled();
  });

  it("clicking a square toggles that phase", async () => {
    const onToggle = vi.fn();
    render(<PhaseFilter counts={counts} selected={["2"]} onToggle={onToggle} onClear={() => undefined} />);
    await userEvent.click(screen.getByRole("button", { name: /^2,/ }));
    expect(onToggle).toHaveBeenLastCalledWith("2");
    await userEvent.click(screen.getByRole("button", { name: /^No phase,/ }));
    expect(onToggle).toHaveBeenLastCalledWith("none");
  });
});

describe("SearchBox", () => {
  const vocab: Suggestion[] = [
    { kind: "concept", label: "Performance status", param: "concept", value: "performance_status", count: 24, words: ["performance", "status", "ecog"] },
    { kind: "limit", label: "Performance status ≤ 1 points", param: "limit", value: "performance_status~<=~1~points", count: 30,
      words: ["performance", "status", "1", "points", "ecog"], limit: { operator: "<=", value: 1, names: ["performance status", "ecog"] } },
  ];
  function Harness({ onPick }: { onPick: (s: Suggestion) => void }) {
    const [q, setQ] = useState("");
    return <SearchBox value={q} onChange={setQ} vocab={vocab} onPick={onPick} />;
  }

  it("is a combobox whose list opens as you type and shows kind and count", async () => {
    render(<Harness onPick={() => undefined} />);
    const box = screen.getByRole("combobox");
    expect(box).toHaveAttribute("aria-expanded", "false");
    await userEvent.type(box, "ecog");
    expect(box).toHaveAttribute("aria-expanded", "true");
    const list = screen.getByRole("listbox");
    expect(box.getAttribute("aria-controls")).toBe(list.id);
    const options = within(list).getAllByRole("option");
    expect(options[0]).toHaveTextContent(/Performance status ≤ 1 points.*Eligibility limit.*30 studies/);
  });

  it("ArrowDown highlights, Enter picks, Escape closes", async () => {
    const onPick = vi.fn();
    render(<Harness onPick={onPick} />);
    const box = screen.getByRole("combobox");
    await userEvent.type(box, "ecog");
    expect(box).not.toHaveAttribute("aria-activedescendant");
    await userEvent.keyboard("{ArrowDown}");
    const first = screen.getAllByRole("option")[0];
    expect(box.getAttribute("aria-activedescendant")).toBe(first.id);
    expect(first).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{Enter}");
    expect(onPick).toHaveBeenCalledWith(vocab[1]);
    await userEvent.type(box, "e");
    await userEvent.keyboard("{Escape}");
    expect(box).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("Enter on a typed limit picks it without highlighting", async () => {
    const onPick = vi.fn();
    render(<Harness onPick={onPick} />);
    await userEvent.type(screen.getByRole("combobox"), "ECOG <= 1{Enter}");
    expect(onPick).toHaveBeenCalledWith(vocab[1]);
  });
});
