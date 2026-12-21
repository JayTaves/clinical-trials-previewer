import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { normalize } from "../data/normalize";
import type { ProcessedStudy, Related, Study } from "../data/types";

// Tests run from web/. Processed files exist after `uv run python -m pipeline build`.
export const processed = (nct: string): ProcessedStudy =>
  JSON.parse(readFileSync(resolve(`../data/processed/studies/${nct}.json`), "utf8"));
export const rawFixture = (nct: string): Study =>
  normalize(JSON.parse(readFileSync(resolve(`../tests/fixtures/raw/${nct}.json`), "utf8")));
export const readJson = (path: string) => JSON.parse(readFileSync(resolve(`../data/processed/${path}`), "utf8"));

export function link(nct: string, direction: Related["direction"], extra: Partial<Related> = {}): Related {
  return {
    nct_id: nct, title: `Study ${nct}`, phase_label: "Phase 2", status_label: "Recruiting",
    relation: "same_sponsor", term: null, reason: "Same lead sponsor: Acme", direction, ...extra,
  };
}
