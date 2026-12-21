import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { link, processed, rawFixture } from "../test/fixtures";
import { AiLabel } from "./AiLabel";
import { AiSummary } from "./AiSummary";
import { HelpTip } from "./HelpTip";
import { StudySidebar } from "./StudySidebar";
import { condition, Eligibility } from "./Eligibility";
import { Footer } from "./Footer";
import { PhaseTrack } from "./PhaseTrack";
import { RelatedPopover } from "./RelatedPopover";
import { SizeBadge } from "./SizeBadge";
import { StatusTimeline } from "./StatusTimeline";

const withRouter = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("PhaseTrack", () => {
  it("highlights both steps of a combined Phase 1/2 study", () => {
    const { container } = render(<PhaseTrack phase={rawFixture("NCT06590857").phase} />);
    expect(screen.getByRole("img", { name: "Phase 1/2 of 4" })).toBeInTheDocument();
    const on = [...container.querySelectorAll(".step.on")].map((g) => g.getAttribute("data-step"));
    expect(on).toEqual(["PHASE1", "PHASE2"]);
  });

  it('shows "Not phased" with an explanation for NA', () => {
    render(<PhaseTrack phase={rawFixture("NCT07853703").phase} />);
    expect(screen.getByText("Not phased")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
});

describe("StatusTimeline", () => {
  const today = new Date(Date.UTC(2026, 11, 21));

  it("dashes estimated segments and says so in text", () => {
    const study = rawFixture("NCT07760649"); // future start, estimated dates
    const { container } = render(<StatusTimeline study={study} today={today} />);
    expect(container.querySelector(".segment.estimated")).not.toBeNull();
    expect(screen.getAllByText("(estimated)").length).toBeGreaterThan(0);
    expect(screen.getByText("Starts")).toBeInTheDocument();
  });

  it("shows a stopped marker and the reason for a terminated study", () => {
    const study = rawFixture("NCT06421636");
    const { container } = render(<StatusTimeline study={study} today={today} />);
    expect(container.querySelector(".marker.stopped")).not.toBeNull();
    expect(screen.getByText(/Sponsor Decision/)).toBeInTheDocument();
  });
});

describe("SizeBadge", () => {
  it("shows the bucket label and whether the count is actual or estimated", () => {
    render(<SizeBadge enrollment={{ count: 120, type: "ESTIMATED", missing: null }} bucket="Large (60–166)" />);
    expect(screen.getByText("Large (60–166)")).toBeInTheDocument();
    expect(screen.getByText(/Estimated/)).toBeInTheDocument();
  });
});

describe("RelatedPopover", () => {
  const links = [link("NCT1", "further_along"), link("NCT2", "earlier_stage"), link("NCT3", "other")];

  it("opens on keyboard focus and groups by direction", async () => {
    withRouter(<RelatedPopover label="Same sponsor" title="Other studies led by Acme" links={links} />);
    const trigger = screen.getByRole("button", { name: /Same sponsor/ });
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    await userEvent.tab();
    expect(trigger).toHaveFocus();
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const panel = screen.getByRole("region", { name: "Other studies led by Acme" });
    const headings = [...panel.querySelectorAll(".popover-heading")].map((h) => h.textContent);
    expect(headings).toEqual(["Earlier stage", "Further along", "Other"]);
    expect(within(panel).getByRole("link", { name: "Study NCT1" })).toHaveAttribute("href", "/study/NCT1");
    await userEvent.keyboard("{Escape}");
    expect(trigger).toHaveAttribute("aria-expanded", "false");
  });

  it("stays open when clicked", async () => {
    withRouter(<RelatedPopover label="Same sponsor" title="t" links={links} />);
    const trigger = screen.getByRole("button", { name: /Same sponsor/ });
    await userEvent.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
  });
});

describe("AiSummary", () => {
  it("labels the summary as AI-generated, with provenance", () => {
    const summary = processed("NCT06211036").enrichment!.summary!;
    render(<AiSummary summary={summary} />);
    expect(screen.getByText("AI-generated")).toBeInTheDocument();
    expect(screen.getByText("How this summary was made")).toBeInTheDocument();
    expect(screen.getAllByText(summary.provenance.model).length).toBeGreaterThan(0);
  });

  it("says when there is no summary", () => {
    render(<AiSummary summary={null} />);
    expect(screen.getByText("AI summary not available for this study.")).toBeInTheDocument();
  });
});

describe("Eligibility", () => {
  it("shows each structured criterion's source text, and the original text in a disclosure", () => {
    const p = processed("NCT06211036");
    const { container } = render(<Eligibility study={p.study} ai={p.enrichment!.eligibility} />);
    const first = p.enrichment!.eligibility!.criteria[0];
    expect(screen.getAllByText(first.source_text).length).toBeGreaterThan(0);
    expect(screen.getByText("Original criteria text from the registry")).toBeInTheDocument();
    expect(container.querySelector("details .criteria-text")).not.toBeNull();
  });

  it('groups criteria without a registry section under "Section not stated in the registry"', () => {
    const p = processed("NCT00132054"); // old NCI format
    render(<Eligibility study={p.study} ai={p.enrichment!.eligibility} />);
    expect(screen.getByRole("heading", { name: "Section not stated in the registry" })).toBeInTheDocument();
  });

  it("groups by effect, so an inclusion 'No X' reads as X under Who can't join", () => {
    const base = { lines: [0], cohorts: [], type: "comorbidity", concept_ids: [], qualifiers: [], operator: null, value: null, unit: null,
      time_window: null, applies_to: "all", any_of_group: null, drugs: [], source_text: "No brain metastases" } as const;
    const p = processed("NCT06211036");
    const ai = { ...p.enrichment!.eligibility!, criteria: [{ ...base, section: "inclusion", effect: "excluded", concept: "brain metastases" } as const] };
    render(<Eligibility study={p.study} ai={ai} />);
    const cant = screen.getByRole("region", { name: "Who can't join" });
    expect(within(cant).getByText("Brain metastases")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Who can join" })).toBeNull();
  });

  it("shows qualifiers, limits, time windows and subgroups in one line", () => {
    const c = { lines: [0], cohorts: [], section: "exclusion", effect: "excluded", type: "comorbidity", concept: "brain metastases", concept_ids: [],
      qualifiers: ["untreated"], operator: null, value: null, unit: null, time_window: "within 28 days", applies_to: "all",
      any_of_group: null, drugs: [], source_text: "x" } as const;
    expect(condition(c)).toBe("Untreated brain metastases (within 28 days)");
    expect(condition({ ...c, qualifiers: ["history", "requiring_treatment"], time_window: null })).toBe("History of brain metastases requiring treatment");
    expect(condition({ ...c, qualifiers: [], concept: "ECOG performance status", operator: "<=", value: 1, unit: "points", time_window: null }))
      .toBe("ECOG performance status <= 1 points");
  });

  it("shows v2 alternatives together and links concepts", () => {
    const p = processed("NCT04155034"); // v2 trial output
    expect(p.enrichment!.eligibility!.version).toBe("v2");
    const concepts = new Map([["brain_metastases", { id: "brain_metastases", label: "Brain metastases", definition: "d", types: ["comorbidity"], study_count: 21 }]]);
    render(<MemoryRouter><Eligibility study={p.study} ai={p.enrichment!.eligibility} concepts={concepts} /></MemoryRouter>);
    expect(screen.getAllByText("Any one of").length).toBeGreaterThan(0);
    const link = screen.getAllByRole("link", { name: /^Brain metastases\s*·\s*21 studies$/ })[0];
    expect(link).toHaveAttribute("href", "/?concept=brain_metastases");
    expect(link).toHaveAccessibleDescription("d");
  });

  it("falls back to the registry text without enrichment", () => {
    const study = rawFixture("NCT07853703");
    render(<Eligibility study={study} ai={null} />);
    expect(screen.getByText(/Structured criteria aren't available/)).toBeInTheDocument();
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

describe("AiLabel", () => {
  it("hides the icon from screen readers", () => {
    const { container } = render(<AiLabel />);
    expect(screen.getByText("AI-generated")).toBeInTheDocument();
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });
});

describe("StudySidebar", () => {
  const today = new Date("2026-12-21");
  it("links the sponsor to its studies", () => {
    const p = processed("NCT04155034");
    render(<MemoryRouter><StudySidebar processed={p} buckets={[]} today={today} /></MemoryRouter>);
    const link = screen.getByRole("link", { name: /SWOG Cancer Research Network/ });
    expect(link.getAttribute("href")).toContain("?sponsor=swog+cancer+research+network");
    expect(screen.getByText(`${p.sponsor_study_count} studies in this sample`)).toBeInTheDocument();
    for (const h of ["Phase", "Timeline", "Size", "Who runs it", "Design"]) expect(screen.getByRole("heading", { name: h })).toBeInTheDocument();
  });

  it("renders for a live study", () => {
    const study = rawFixture("NCT06590857");
    const p = { study, enrichment: null, terms: [], related: [], enrollment_bucket: null, sponsor_study_count: 0 };
    render(<MemoryRouter><StudySidebar processed={p} buckets={[]} today={today} /></MemoryRouter>);
    expect(screen.queryByText(/studies in this sample/)).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Who runs it" })).toBeInTheDocument();
  });
});
