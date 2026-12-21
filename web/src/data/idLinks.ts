import type { SecondaryId } from "./types";

const EUDRACT = /^\d{4}-\d{6}-\d{2}$/;
const CTIS = /^\d{4}-5\d{5}-\d{2}(-\d{2})?$/;
const CTRP = /^NCI-\d{4}-\d{5}$/;
const CTIS_DOMAINS = new Set(["eu ct number", "eu-ctr"]);

/** A link to the study's record in another registry, only for id formats checked to open the right record. */
export function idLink(s: SecondaryId): string | null {
  const id = s.id.trim();
  const q = encodeURIComponent(id);
  if (s.type === "CTIS" || CTIS_DOMAINS.has((s.domain ?? "").trim().toLowerCase()) || (CTIS.test(id) && s.type !== "EUDRACT_NUMBER"))
    return `https://euclinicaltrials.eu/search-for-clinical-trials/?lang=en&EUCT=${q}`;
  if (s.type === "EUDRACT_NUMBER" || EUDRACT.test(id)) return `https://www.clinicaltrialsregister.eu/ctr-search/search?query=${q}`;
  if (CTRP.test(id)) return `https://www.cancer.gov/research/participate/clinical-trials-search/v?id=${q}`;
  if (s.type === "NIH") return `https://reporter.nih.gov/search/results?query=${q}`;
  return null;
}
