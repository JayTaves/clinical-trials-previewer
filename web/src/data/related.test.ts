import { describe, expect, it } from "vitest";
import { link } from "../test/fixtures";
import { rankRelated } from "./related";

describe("rankRelated", () => {
  it("deduplicates and merges reasons", () => {
    const out = rankRelated([
      link("A", "further_along"),
      link("A", "further_along", { relation: "shared_term", reason: "Both involve etoposide", term: "drug:name:etoposide" }),
    ]);
    expect(out.further).toHaveLength(1);
    expect(out.further[0].reasons).toEqual(["Same lead sponsor: Acme", "Both involve etoposide"]);
  });

  it("ranks studies related in more ways first, then by the strongest relation", () => {
    const out = rankRelated([
      link("S", "earlier_stage"),
      link("E", "earlier_stage", { relation: "similar_eligibility", reason: "Similar eligibility criteria (40% overlap)" }),
      link("M", "earlier_stage", { relation: "shared_term", reason: "Both involve x", term: "mesh:x" }),
      link("M", "earlier_stage"),
    ]);
    expect(out.earlier.map((s) => s.nct_id)).toEqual(["M", "E", "S"]);
  });

  it("caps each column at 5", () => {
    const out = rankRelated(Array.from({ length: 8 }, (_, i) => link(`N${i}`, "further_along")));
    expect(out.further).toHaveLength(5);
  });

  it("sends not-comparable studies to other, uncapped", () => {
    const out = rankRelated(Array.from({ length: 7 }, (_, i) => link(`O${i}`, "other")));
    expect(out.other).toHaveLength(7);
    expect(out.earlier).toEqual([]);
  });
});
