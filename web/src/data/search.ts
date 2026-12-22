import { PHASE_CHOICES, phaseMatches } from "./phases";
import type { ConceptSummary, IndexLimit, IndexRow, TermSummary } from "./types";

/** A structured filter the search box can suggest; picking it sets `param=value` on the study list's URL. */
export type Suggestion = {
  kind: "concept" | "limit" | "term" | "drug" | "sponsor" | "phase" | "status";
  label: string;
  param: string;
  value: string;
  count: number;
  /** Lowercased words of the label and any synonyms (ECOG, ANC); typed words match their starts. */
  words: string[];
  /** A limit's operator and value, and its concept's lowercased names, for matching a typed limit. */
  limit?: { operator: string; value: number; names: string[] };
};

export const KIND_LABEL: Record<Suggestion["kind"], string> = {
  concept: "Eligibility mentions",
  limit: "Eligibility limit",
  term: "Topic",
  drug: "Drug",
  sponsor: "Sponsor",
  phase: "Phase",
  status: "Status",
};

const OPS: Record<string, string> = { ">=": "≥", "<=": "≤" };
const TYPED_OPS: Record<string, string> = { "≤": "<=", "=<": "<=", "≥": ">=", "=>": ">=" };

/** `concept~operator~value~unit`: limits that differ only in unit (mg/dL vs × ULN) stay apart. */
export const limitKey = (l: IndexLimit) => `${l.concept_id}~${l.operator}~${l.value}~${l.unit ?? ""}`;

export function limitLabel(l: IndexLimit, concepts: Map<string, ConceptSummary>): string {
  const name = concepts.get(l.concept_id)?.label ?? l.concept_id;
  return `${name} ${OPS[l.operator] ?? l.operator} ${l.value}${l.unit ? ` ${l.unit}` : ""}`;
}

const words = (text: string) =>
  text.toLowerCase().replace(/[≤≥<>=]/g, " ").split(/[^\p{L}\p{N}.+]+/u).filter((w) => w && w !== ".");

/** Every suggestion the sample supports, each with how many studies it would keep; empty ones are left out. */
export function buildVocabulary(rows: IndexRow[], concepts: Map<string, ConceptSummary>, terms: TermSummary[]): Suggestion[] {
  const out: Suggestion[] = [];
  const count = (test: (r: IndexRow) => boolean) => rows.filter(test).length;
  const names = (id: string) => {
    const c = concepts.get(id);
    return [c?.label ?? id, ...(c?.synonyms ?? [])].map((n) => n.toLowerCase());
  };
  const add = (s: Omit<Suggestion, "words">, synonyms: string[] = []) => {
    if (s.count > 0) out.push({ ...s, words: [...new Set([s.label, ...synonyms].flatMap(words))] });
  };

  for (const c of concepts.values())
    add({ kind: "concept", label: c.label, param: "concept", value: c.id, count: count((r) => r.concepts.includes(c.id)) }, names(c.id));
  const limits = new Map<string, { limit: IndexLimit; count: number }>();
  for (const r of rows) // each distinct limit once per study
    for (const [key, limit] of new Map(r.limits.map((l) => [limitKey(l), l])))
      limits.set(key, { limit, count: (limits.get(key)?.count ?? 0) + 1 });
  for (const [key, { limit: l, count: n }] of limits) {
    const conceptNames = names(l.concept_id);
    add({ kind: "limit", label: limitLabel(l, concepts), param: "limit", value: key, count: n,
      limit: { operator: l.operator, value: l.value, names: conceptNames } }, conceptNames);
  }
  for (const t of terms)
    add({ kind: t.kind === "drug" ? "drug" : "term", label: t.label, param: "term", value: t.key, count: count((r) => r.terms.includes(t.key)) });
  const sponsors = new Map<string, string>();
  for (const r of rows) if (r.sponsor_key && r.sponsor && !sponsors.has(r.sponsor_key)) sponsors.set(r.sponsor_key, r.sponsor);
  for (const [key, name] of sponsors) add({ kind: "sponsor", label: name, param: "sponsor", value: key, count: count((r) => r.sponsor_key === key) });
  for (const { choice, name } of PHASE_CHOICES.filter((c) => c.choice !== "any"))
    add({ kind: "phase", label: name, param: "phase", value: choice, count: count((r) => phaseMatches(r, choice)) });
  for (const g of new Set(rows.map((r) => r.status_group)))
    add({ kind: "status", label: g, param: "status", value: g, count: count((r) => r.status_group === g) });
  return out;
}

/** A typed limit such as "ecog <= 1" or "ANC ≥ 1.5", when it names a known concept and a limit the data has. */
export function parseLimit(query: string, vocab: Suggestion[]): Suggestion | null {
  const m = query.trim().match(/^(.+?)\s*(<=|>=|=<|=>|≤|≥|<|>|=)\s*(-?\d+(?:\.\d+)?)\b/);
  if (!m) return null;
  const name = m[1].toLowerCase().replace(/\s+/g, " ").trim();
  const op = TYPED_OPS[m[2]] ?? m[2];
  const value = Number(m[3]);
  const hits = vocab.filter((s) => s.limit?.operator === op && s.limit.value === value && s.limit.names.includes(name));
  return hits.sort((a, b) => b.count - a.count)[0] ?? null;
}

/** Suggestions whose names contain the most typed words (as word starts), ties to the larger study count. */
export function suggest(vocab: Suggestion[], query: string, max = 8): Suggestion[] {
  const typed = words(query);
  if (!typed.length) return [];
  const exact = parseLimit(query, vocab);
  const scored = vocab
    .filter((s) => s !== exact)
    .map((s) => ({ s, score: typed.filter((w) => s.words.some((h) => h.startsWith(w))).length }))
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score || b.s.count - a.s.count || a.s.label.length - b.s.label.length)
    .map((x) => x.s);
  return [...(exact ? [exact] : []), ...scored].slice(0, max);
}
