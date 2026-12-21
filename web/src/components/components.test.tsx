import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { link, processed, rawFixture } from "../test/fixtures";
import { AiSummary } from "./AiSummary";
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

  it("doesn't show double negatives", () => {
    const base = { line: 0, type: "comorbidity", value: null, unit: null, time_window: null, source_text: "x" } as const;
    // "No documented prior brain metastases" under exclusion: shown as the excluding condition, no "Not".
    expect(condition({ ...base, section: "exclusion", concept: "prior brain metastases", operator: "absent", negated: true })).toBe("prior brain metastases");
    // An inclusion criterion requiring absence reads "No ...".
    expect(condition({ ...base, section: "inclusion", concept: "brain metastases", operator: "absent", negated: true })).toBe("No brain metastases");
    expect(condition({ ...base, section: "inclusion", concept: "measurable disease", operator: "present", negated: false })).toBe("measurable disease");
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
