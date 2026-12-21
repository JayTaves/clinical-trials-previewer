import { PHASE_CHOICES, phaseMatches } from "../components/PhaseFilter";
import type { ConceptSummary, IndexLimit, IndexRow, TermSummary } from "./types";

/** A structured filter the search box can suggest; picking it sets `param=value` on the study list's URL. */
export type Suggestion = {
  kind: "concept" | "limit" | "term" | "drug" | "sponsor" | "phase" | "status";
  label: string;
  param: string;
  value: string;
  count: number;
  /** Lowercased names that match it: the label plus any synonyms (ECOG, ANC). */
  aliases: string[];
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

const OPS: Record<string, string> = { ">=": "≥", "<=": "≤", ">": ">", "<": "<", "=": "=" };
const TYPED_OPS: Record<string, string> = { "≤": "<=", "=<": "<=", "≥": ">=", "=>": ">=" };
const PHASE_LABEL: Record<string, string> = { early1: "Early Phase 1", none: "No phase" };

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
  const names = (id: string, label: string) => [label, ...(concepts.get(id)?.synonyms ?? [])].map((n) => n.toLowerCase());
  const add = (s: Omit<Suggestion, "aliases"> & { aliases?: string[] }) => {
    if (s.count > 0) out.push({ ...s, aliases: s.aliases ?? [s.label.toLowerCase()] });
  };

  for (const c of concepts.values())
    add({ kind: "concept", label: c.label, param: "concept", value: c.id, count: count((r) => r.concepts.includes(c.id)), aliases: names(c.id, c.label) });
  const limits = new Map<string, IndexLimit>();
  for (const r of rows) for (const l of r.limits) limits.set(limitKey(l), l);
  for (const [key, l] of limits) {
    const label = limitLabel(l, concepts);
    add({ kind: "limit", label, param: "limit", value: key, count: count((r) => r.limits.some((x) => limitKey(x) === key)),
      aliases: [label.toLowerCase(), ...names(l.concept_id, concepts.get(l.concept_id)?.label ?? l.concept_id)] });
  }
  for (const t of terms)
    add({ kind: t.kind === "drug" ? "drug" : "term", label: t.label, param: "term", value: t.key, count: count((r) => r.terms.includes(t.key)) });
  const sponsors = new Map<string, string>();
  for (const r of rows) if (r.sponsor_key && r.sponsor && !sponsors.has(r.sponsor_key)) sponsors.set(r.sponsor_key, r.sponsor);
  for (const [key, name] of sponsors) add({ kind: "sponsor", label: name, param: "sponsor", value: key, count: count((r) => r.sponsor_key === key) });
  for (const c of PHASE_CHOICES.filter((c) => c !== "any"))
    add({ kind: "phase", label: PHASE_LABEL[c] ?? `Phase ${c}`, param: "phase", value: c, count: count((r) => phaseMatches(r, c)) });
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
  const hits = vocab.filter((s) => {
    if (s.kind !== "limit") return false;
    const [, sop, sval] = s.value.split("~");
    return sop === op && Number(sval) === value && s.aliases.slice(1).includes(name);
  });
  return hits.sort((a, b) => b.count - a.count)[0] ?? null;
}

/** Suggestions whose names contain the most typed words (as word starts), ties to the larger study count. */
export function suggest(vocab: Suggestion[], query: string, max = 8): Suggestion[] {
  const typed = words(query);
  if (!typed.length) return [];
  const exact = parseLimit(query, vocab);
  const scored = vocab
    .filter((s) => s !== exact)
    .map((s) => {
      const have = new Set(s.aliases.flatMap(words));
      return { s, score: typed.filter((w) => [...have].some((h) => h.startsWith(w))).length };
    })
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score || b.s.count - a.s.count || a.s.label.length - b.s.label.length)
    .map((x) => x.s);
  return [...(exact ? [exact] : []), ...scored].slice(0, max);
}
