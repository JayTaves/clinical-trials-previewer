import { normalize } from "./normalize";
import type { Study } from "./types";

export const API = "https://clinicaltrials.gov/api/v2";
// Only what the study page shows; results, contacts and documents are never requested.
export const LIVE_FIELDS = "protocolSection,derivedSection,hasResults";

export type LiveResult = { kind: "ok"; study: Study } | { kind: "not_found" } | { kind: "error"; message: string };

/** Fetch one study straight from ClinicalTrials.gov (it allows cross-origin requests) and normalize it. */
export async function fetchLive(nct: string, fetchFn: typeof fetch = fetch): Promise<LiveResult> {
  let response: Response;
  try {
    response = await fetchFn(`${API}/studies/${encodeURIComponent(nct)}?fields=${encodeURIComponent(LIVE_FIELDS)}`);
  } catch {
    return { kind: "error", message: "Couldn't reach ClinicalTrials.gov. Check your connection and try again." };
  }
  if (response.status === 404) return { kind: "not_found" };
  if (!response.ok) return { kind: "error", message: `ClinicalTrials.gov returned an error (HTTP ${response.status}).` };
  try {
    return { kind: "ok", study: normalize(await response.json()) };
  } catch {
    return { kind: "error", message: "ClinicalTrials.gov returned a record this site couldn't read." };
  }
}
