import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AiLabel } from "../components/AiLabel";
import { FilterChips, type FilterOption } from "../components/FilterChips";
import { PhaseFilter } from "../components/PhaseFilter";
import { SearchBox } from "../components/SearchBox";
import { PHASE_CHOICES, phaseMatches } from "../data/phases";
import { buildVocabulary, limitKey, type Suggestion } from "../data/search";
import { loadAggregates, loadConcepts, loadIndex, loadTerms } from "../data/load";
import type { Aggregates, ConceptSummary, IndexFile, IndexRow, TermSummary } from "../data/types";

function options(rows: IndexRow[], key: "status_group", order: string[]): FilterOption[] {
  const counts = new Map<string, number>();
  for (const r of rows) counts.set(r[key], (counts.get(r[key]) ?? 0) + 1);
  return order.filter((v) => counts.has(v)).map((v) => ({ value: v, label: v, count: counts.get(v)! }));
}

/** Free text: every typed word appears in the study's ID, title, summary, sponsor, or its topic, drug and requirement names (with synonyms such as ECOG). */
function matches(row: IndexRow, q: string, termLabels: Map<string, string>, concepts: Map<string, ConceptSummary>): boolean {
  if (!q) return true;
  const names = [...row.terms.map((k) => termLabels.get(k) ?? ""), ...row.concepts.flatMap((c) => [concepts.get(c)?.label ?? "", ...(concepts.get(c)?.synonyms ?? [])])];
  const hay = `${row.nct_id} ${row.title} ${row.summary ?? ""} ${row.sponsor ?? ""} ${names.join(" ")}`.toLowerCase();
  return q.toLowerCase().split(/\s+/).every((w) => hay.includes(w));
}

export function IndexPage() {
  const [index, setIndex] = useState<IndexFile | null>(null);
  const [aggregates, setAggregates] = useState<Aggregates | null>(null);
  const [concepts, setConcepts] = useState<Map<string, ConceptSummary>>(new Map());
  const [terms, setTerms] = useState<TermSummary[]>([]);
  const termLabels = useMemo(() => new Map(terms.map((t) => [t.key, t.label])), [terms]);
  const [error, setError] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();

  useEffect(() => {
    document.title = "Small cell lung cancer trials · Clinical Trials Previewer";
    Promise.all([loadIndex(), loadAggregates()])
      .then(([i, a]) => {
        setIndex(i);
        setAggregates(a);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
    loadConcepts()
      .then((f) => setConcepts(new Map(f.concepts.map((c) => [c.id, c]))))
      .catch(() => undefined); // only labels the concept filter
    loadTerms()
      .then((f) => setTerms(f.terms))
      .catch(() => undefined); // labels the topic and drug filters and feeds search suggestions
  }, []);

  // Unknown values (such as round 1's "Phase 3") are ignored, so old links show every phase.
  const phases = params.getAll("phase").filter((v) => v !== "any" && PHASE_CHOICES.some((c) => c.choice === v));
  const statuses = params.getAll("status");
  const aiOnly = params.get("ai") === "1";
  const q = params.get("q") ?? "";
  const conceptIds = params.getAll("concept");
  const termKeys = params.getAll("term");
  const limitKeys = params.getAll("limit");
  const sponsor = params.get("sponsor");
  const sets = params.getAll("set");

  // Every filter but the phase choice, so each phase square can count what choosing it would show.
  const unphased = useMemo(() => {
    if (!index) return [];
    return index.studies
      .filter((r) => !statuses.length || statuses.includes(r.status_group))
      .filter((r) => (!aiOnly || r.enriched) && matches(r, q, termLabels, concepts))
      .filter((r) => limitKeys.every((k) => r.limits.some((l) => limitKey(l) === k)))
      .filter((r) => conceptIds.every((c) => r.concepts.includes(c)) && termKeys.every((t) => r.terms.includes(t)))
      .filter((r) => !sponsor || r.sponsor_key === sponsor)
      .filter((r) => !sets.length || sets.includes(r.in_universe ? "sclc" : "other"))
      .sort((a, b) => Number(b.enriched) - Number(a.enriched) || Number(b.in_universe) - Number(a.in_universe)
        || (b.start ?? "").localeCompare(a.start ?? ""));
  }, [index, statuses.join("|"), aiOnly, q, conceptIds.join("|"), termKeys.join("|"), limitKeys.join("|"), sponsor, sets.join("|"), termLabels, concepts]); // eslint-disable-line react-hooks/exhaustive-deps
  const vocab = useMemo(() => (index ? buildVocabulary(index.studies, concepts, terms) : []), [index, concepts, terms]);
  const rows = useMemo(
    () => (phases.length ? unphased.filter((r) => phases.some((c) => phaseMatches(r, c))) : unphased),
    [unphased, phases.join("|")], // eslint-disable-line react-hooks/exhaustive-deps
  );
  const phaseCounts = useMemo(
    () => Object.fromEntries(PHASE_CHOICES.map(({ choice }) => [choice, unphased.filter((r) => phaseMatches(r, choice)).length])),
    [unphased],
  );

  const update = (fn: (p: URLSearchParams) => void) => {
    const next = new URLSearchParams(params);
    fn(next);
    setParams(next, { replace: true });
  };
  const toggle = (key: string, value: string) =>
    update((p) => {
      const values = p.getAll(key);
      p.delete(key);
      for (const v of values.includes(value) ? values.filter((x) => x !== value) : [...values, value]) p.append(key, v);
    });
  const reset = () => setParams(new URLSearchParams(), { replace: true });
  // A picked suggestion becomes a filter and clears the text; sponsor takes one value, the rest add up.
  const pickSuggestion = (s: Suggestion) =>
    update((p) => {
      p.delete("q");
      if (s.param === "sponsor") p.set(s.param, s.value);
      else if (!p.getAll(s.param).includes(s.value)) p.append(s.param, s.value);
    });

  if (error) return <p role="alert">Couldn't load the study list: {error}</p>;
  if (!index || !aggregates) return <p role="status">Loading studies…</p>;

  const enrichedCount = index.studies.filter((r) => r.enriched).length;
  const otherCount = index.studies.filter((r) => !r.in_universe).length;
  const setOptions: FilterOption[] = [
    { value: "sclc", label: "Small cell lung cancer", count: index.studies.length - otherCount },
    { value: "other", label: "Other cancers", count: otherCount },
  ];
  const sponsorName = sponsor ? index.studies.find((r) => r.sponsor_key === sponsor)?.sponsor ?? sponsor : null;
  const chips: { key: string; value: string; label: string; kind: string }[] = [
    ...conceptIds.map((id) => ({ key: "concept", value: id, label: concepts.get(id)?.label ?? id, kind: "Eligibility mentions" })),
    ...termKeys.map((k) => ({ key: "term", value: k, label: termLabels.get(k) ?? k, kind: k.startsWith("drug:") ? "Drug" : "Topic" })),
    ...limitKeys.map((k) => ({ key: "limit", value: k, label: vocab.find((s) => s.param === "limit" && s.value === k)?.label ?? k, kind: "Eligibility limit" })),
    ...(sponsor ? [{ key: "sponsor", value: sponsor, label: sponsorName ?? sponsor, kind: "Sponsor" }] : []),
  ];
  return (
    <div className="index">
      <h1>Small cell lung cancer trials</h1>
      <p className="lead">
        ClinicalTrials.gov lists {aggregates.universe_count.toLocaleString("en-US")} studies of small cell lung cancer.
        This site includes {index.studies.length - otherCount} of them, picked to cover every phase and status
        {otherCount > 0 && <>, plus {otherCount} studies of other cancers that test a treatment also studied in small cell lung cancer</>}.{" "}
        {enrichedCount} have an AI-written plain-language summary and structured eligibility.
      </p>

      <form className="filters" role="search" onSubmit={(e) => e.preventDefault()}>
        <SearchBox
          value={q}
          onChange={(v) => update((p) => (v ? p.set("q", v) : p.delete("q")))}
          vocab={vocab}
          onPick={pickSuggestion}
        />
        <PhaseFilter
          counts={phaseCounts}
          selected={phases}
          onToggle={(v) => toggle("phase", v)}
          onClear={() => update((p) => p.delete("phase"))}
        />
        <FilterChips legend="Status" options={options(index.studies, "status_group", aggregates.status_order)} selected={statuses} onToggle={(v) => toggle("status", v)} />
        {otherCount > 0 && <FilterChips legend="Cancer" options={setOptions} selected={sets} onToggle={(v) => toggle("set", v)} />}
        <label className="checkbox">
          <input type="checkbox" checked={aiOnly} onChange={() => update((p) => (aiOnly ? p.delete("ai") : p.set("ai", "1")))} />
          Only studies with AI summaries
        </label>
        {chips.length > 0 && (
          <fieldset className="filter">
            <legend>Filtered by</legend>
            <ul className="chips">
              {chips.map((c) => (
                <li key={`${c.key}-${c.value}`}>
                  <button type="button" className="chip chip-toggle" aria-pressed="true" onClick={() => toggle(c.key, c.value)}>
                    {c.label} <span className="chip-kind">· {c.kind}</span> <span aria-hidden="true">×</span>
                    <span className="visually-hidden"> (remove filter)</span>
                  </button>
                </li>
              ))}
            </ul>
          </fieldset>
        )}
      </form>

      <p className="count" aria-live="polite">
        Showing {rows.length} of {index.studies.length}
      </p>
      {rows.length === 0 ? (
        <div className="empty">
          <p>No studies match these filters.</p>
          <button type="button" onClick={reset}>
            Reset filters
          </button>
        </div>
      ) : (
        <ul className="study-list">
          {rows.map((r) => (
            <li key={r.nct_id} className="study-row">
              <Link to={`/study/${r.nct_id}`} className="study-row-title">
                {r.title}
              </Link>
              {r.summary && (
                <p className="study-row-summary">
                  <AiLabel text="AI summary" />{" "}
                  {r.summary}
                </p>
              )}
              <p className="study-row-meta small">
                <span>{r.nct_id}</span> · <span>{r.phase_label}</span> · <span>{r.status_label}</span>
                {r.enrollment_count !== null && <> · {r.enrollment_count.toLocaleString("en-US")} participants{r.enrollment_type === "ESTIMATED" ? " (estimated)" : ""}</>}
                {r.start && <> · {r.start.slice(0, 4)}</>}
                {r.sponsor && <> · {r.sponsor}</>}
                {!r.in_universe && <> · <span className="badge">Not small cell lung cancer</span></>}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
