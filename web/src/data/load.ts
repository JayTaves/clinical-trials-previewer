import type { Aggregates, ConceptsFile, ConceptSummary, ConditionTree, IndexFile, ProcessedStudy, Taxonomy, TermsFile } from "./types";

export type ConceptMap = Map<string, ConceptSummary>;

/** URL of a data file, relative to the site's base path (works on GitHub Pages and in dev). */
function dataUrl(path: string): string {
  return `${import.meta.env.BASE_URL}data/${path}`;
}

const cache = new Map<string, Promise<unknown>>();

/** Forget every loaded file; tests call it so each one sees its own stubbed fetch. */
export function clearDataCache(): void {
  cache.clear();
}

async function getJson<T>(path: string): Promise<T | null> {
  const response = await fetch(dataUrl(path));
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`Couldn't load ${path} (HTTP ${response.status})`);
  // Dev servers answer a missing file with index.html (status 200); treat anything but JSON as missing.
  if (!(response.headers.get("content-type") ?? "").includes("json")) return null;
  return (await response.json()) as T;
}

/** One request per file; a missing file or a failed request isn't kept, so it is tried again next time. */
function cached<T>(path: string): Promise<T | null> {
  if (!cache.has(path)) {
    const promise = getJson<T>(path);
    const forget = () => cache.get(path) === promise && cache.delete(path);
    promise.then((value) => value === null && forget(), forget);
    cache.set(path, promise);
  }
  return cache.get(path) as Promise<T | null>;
}

async function required<T>(path: string): Promise<T> {
  const value = await cached<T>(path);
  if (value === null) throw new Error(`Missing data file ${path}`);
  return value;
}

export const loadIndex = () => required<IndexFile>("index.json");
export const loadAggregates = () => required<Aggregates>("aggregates.json");
export const loadTaxonomy = () => required<Taxonomy>("taxonomy.json");
/** The eligibility concepts by id. */
export const loadConceptMap = async (): Promise<ConceptMap> =>
  new Map((await required<ConceptsFile>("concepts.json")).concepts.map((c) => [c.id, c]));
export const loadConditionTree = () => required<ConditionTree>("condition_tree.json");
export const loadTerms = () => required<TermsFile>("terms.json");

/** The processed record for a cached study, or null when the study isn't in the cached sample. */
export const loadStudy = (nct: string) => cached<ProcessedStudy>(`studies/${nct}.json`);
