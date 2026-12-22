import type { Related } from "./types";

export type RankedStudy = Pick<Related, "nct_id" | "title" | "phase_label" | "status_label"> & { reasons: string[] };

const STRENGTH: Record<Related["relation"], number> = { similar_eligibility: 0, shared_term: 1, same_sponsor: 2 };

/**
 * One entry per related study, with every reason it's related. Studies related in more ways rank first, then by
 * their strongest relation (similar eligibility, then a shared topic or drug, then the same sponsor).
 */
export function rankRelated(related: Related[], perColumn = 5): { earlier: RankedStudy[]; further: RankedStudy[]; other: RankedStudy[] } {
  const by = new Map<string, { study: RankedStudy; relations: Set<Related["relation"]>; best: number; direction: Related["direction"] }>();
  for (const r of related) {
    let e = by.get(r.nct_id);
    if (!e) {
      e = {
        study: { nct_id: r.nct_id, title: r.title, phase_label: r.phase_label, status_label: r.status_label, reasons: [] },
        relations: new Set(), best: STRENGTH[r.relation], direction: r.direction,
      };
      by.set(r.nct_id, e);
    }
    e.relations.add(r.relation);
    e.best = Math.min(e.best, STRENGTH[r.relation]);
    if (!e.study.reasons.includes(r.reason)) e.study.reasons.push(r.reason);
  }
  const ranked = [...by.values()].sort(
    (a, b) => b.relations.size - a.relations.size || a.best - b.best || a.study.nct_id.localeCompare(b.study.nct_id),
  );
  const pick = (d: Related["direction"]) => ranked.filter((e) => e.direction === d).map((e) => e.study);
  return { earlier: pick("earlier_stage").slice(0, perColumn), further: pick("further_along").slice(0, perColumn), other: pick("other") };
}
