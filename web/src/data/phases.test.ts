import { describe, expect, it } from "vitest";
import { phaseMatches } from "./phases";

describe("phaseMatches", () => {
  it("matches combined phases under each, and unphased studies under none", () => {
    const p12 = { phases: ["PHASE1", "PHASE2"] };
    expect(phaseMatches(p12, "1") && phaseMatches(p12, "2")).toBe(true);
    expect(phaseMatches(p12, "3")).toBe(false);
    expect(phaseMatches({ phases: [] }, "none")).toBe(true);
    expect(phaseMatches({ phases: ["EARLY_PHASE1"] }, "early1")).toBe(true);
    expect([p12, { phases: [] }].every((r) => phaseMatches(r, "any"))).toBe(true);
  });
});
