import type { Aggregates, ConceptsFile, IndexFile, ProcessedStudy, Taxonomy, TermsFile } from "./types";

/** URL of a data file, relative to the site's base path (works on GitHub Pages and in dev). */
export function dataUrl(path: string): string {
  return `${import.meta.env.BASE_URL}data/${path}`;
}

export class DataError extends Error {}

const cache = new Map<string, Promise<unknown>>();

async function getJson<T>(path: string, fetchFn: typeof fetch): Promise<T | null> {
  const response = await fetchFn(dataUrl(path));
  if (response.status === 404) return null;
  if (!response.ok) throw new DataError(`Couldn't load ${path} (HTTP ${response.status})`);
  // Dev servers answer a missing file with index.html (status 200); treat anything but JSON as missing.
  if (!(response.headers.get("content-type") ?? "").includes("json")) return null;
  return (await response.json()) as T;
}

function cached<T>(path: string, fetchFn: typeof fetch): Promise<T | null> {
  if (fetchFn !== fetch) return getJson<T>(path, fetchFn); // tests: no caching
  if (!cache.has(path)) {
    const promise = getJson<T>(path, fetchFn);
    promise.catch(() => cache.delete(path)); // let a failed request be retried
    cache.set(path, promise);
  }
  return cache.get(path) as Promise<T | null>;
}

async function required<T>(path: string, fetchFn: typeof fetch): Promise<T> {
  const value = await cached<T>(path, fetchFn);
  if (value === null) throw new DataError(`Missing data file ${path}`);
  return value;
}

export const loadIndex = (fetchFn: typeof fetch = fetch) => required<IndexFile>("index.json", fetchFn);
export const loadAggregates = (fetchFn: typeof fetch = fetch) => required<Aggregates>("aggregates.json", fetchFn);
export const loadTaxonomy = (fetchFn: typeof fetch = fetch) => required<Taxonomy>("taxonomy.json", fetchFn);
export const loadConcepts = (fetchFn: typeof fetch = fetch) => required<ConceptsFile>("concepts.json", fetchFn);
export const loadTerms = (fetchFn: typeof fetch = fetch) => required<TermsFile>("terms.json", fetchFn);

/** The processed record for a cached study, or null when the study isn't in the cached sample. */
export const loadStudy = (nct: string, fetchFn: typeof fetch = fetch) =>
  cached<ProcessedStudy>(`studies/${nct}.json`, fetchFn);
