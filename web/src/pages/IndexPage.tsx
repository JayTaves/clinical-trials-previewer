import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AiLabel } from "../components/AiLabel";
import { FilterChips } from "../components/FilterChips";
import { PhaseFilter } from "../components/PhaseFilter";
import { SearchBox } from "../components/SearchBox";
import { PHASE_CHOICES, phaseMatches } from "../data/phases";
import { buildVocabulary, limitKey, type Suggestion } from "../data/search";
import { CLASS_LABELS, LINE_LABELS, STAGE_LABELS, hasOverviewFilters, matchesOverview, readOverviewFilters, type DrugClass, type Line, type Stage } from "../data/overview";
import { loadAggregates, loadConceptMap, loadIndex, loadTerms, type ConceptMap } from "../data/load";
import type { Aggregates, IndexFile, IndexRow, TermSummary } from "../data/types";

/** The study list's filters, read from its URL. */
function readFilters(params: URLSearchParams) {
  return {
    // Unknown values (such as round 1's "Phase 3") are ignored, so old links show every phase.
    phases: params.getAll("phase").filter((v) => v !== "any" && PHASE_CHOICES.some((c) => c.choice === v)),
    statuses: params.getAll("status"),
    sets: params.getAll("set"),
    aiOnly: params.get("ai") === "1",
    q: params.get("q") ?? "",
    conceptIds: params.getAll("concept"),
    termKeys: params.getAll("term"),
    limitKeys: params.getAll("limit"),
    sponsor: params.get("sponsor"),
    overview: readOverviewFilters(params),
  };
}

/** The list shows this many matches at a time. */
export const PAGE_SIZE = 100;

/** Free text: every typed word appears in the study's ID, title, summary, sponsor, or its topic, drug and requirement names (with synonyms such as ECOG). */
function matches(row: IndexRow, q: string, termLabels: Map<string, string>, concepts: ConceptMap): boolean {
  if (!q) return true;
  const names = [
    ...row.terms.map((k) => termLabels.get(k) ?? ""),
    ...row.concepts.flatMap((id) => {
      const c = concepts.get(id);
      return c ? [c.label, ...c.synonyms] : [];
    }),
  ];
  const hay = `${row.nct_id} ${row.title} ${row.summary ?? ""} ${row.sponsor ?? ""} ${names.join(" ")}`.toLowerCase();
  return q.toLowerCase().split(/\s+/).every((w) => hay.includes(w));
}

const setOf = (r: IndexRow) => (r.in_universe ? "sclc" : "other");

function tally(values: string[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const v of values) counts.set(v, (counts.get(v) ?? 0) + 1);
  return counts;
}

export function IndexPage() {
  const [index, setIndex] = useState<IndexFile | null>(null);
  const [aggregates, setAggregates] = useState<Aggregates | null>(null);
  const [concepts, setConcepts] = useState<ConceptMap>(new Map());
  const [terms, setTerms] = useState<TermSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => readFilters(params), [params]);
  const { phases, statuses, sets, aiOnly, q, conceptIds, termKeys, limitKeys, sponsor } = filters;

  useEffect(() => {
    document.title = "Small cell lung cancer trials · Clinical Trials Previewer";
    let cancelled = false;
    Promise.all([loadIndex(), loadAggregates()])
      .then(([i, a]) => {
        if (cancelled) return;
        setIndex(i);
        setAggregates(a);
      })
      .catch((e: unknown) => !cancelled && setError(e instanceof Error ? e.message : String(e)));
    loadConceptMap()
      .then((m) => !cancelled && setConcepts(m))
      .catch(() => undefined); // labels the concept filter and feeds search
    return () => {
      cancelled = true;
    };
  }, []);

  // Topic and drug names label term filters, match free text and feed search suggestions; loaded once one needs them.
  const needTerms = termKeys.length > 0 || q !== "";
  useEffect(() => {
    if (!needTerms || terms) return;
    let cancelled = false;
    loadTerms()
      .then((f) => !cancelled && setTerms(f.terms))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [needTerms, terms]);

  const termLabels = useMemo(() => new Map((terms ?? []).map((t) => [t.key, t.label])), [terms]);
  const vocab = useMemo(() => (index ? buildVocabulary(index.studies, concepts, terms ?? []) : []), [index, concepts, terms]);
  const sorted = useMemo(
    () =>
      [...(index?.studies ?? [])].sort((a, b) => Number(b.enriched) - Number(a.enriched)
        || Number(b.in_universe) - Number(a.in_universe) || (b.start ?? "").localeCompare(a.start ?? "")),
    [index],
  );
  // The shown rows, and for the phase, status and cancer choices what picking each would show under the other filters.
  const { rows, phaseCounts, statusCounts, setCounts } = useMemo(() => {
    const f = filters;
    const keep = (except?: "phase" | "status" | "set") =>
      sorted.filter((r) =>
        (except === "phase" || !f.phases.length || f.phases.some((c) => phaseMatches(r, c)))
        && (except === "status" || !f.statuses.length || f.statuses.includes(r.status_group))
        && (except === "set" || !f.sets.length || f.sets.includes(setOf(r)))
        && (!f.aiOnly || r.enriched)
        && (!f.sponsor || r.sponsor_key === f.sponsor)
        && f.conceptIds.every((c) => r.concepts.includes(c))
        && f.termKeys.every((t) => r.terms.includes(t))
        && f.limitKeys.every((k) => r.limits.some((l) => limitKey(l) === k))
        && matchesOverview(r, f.overview)
        && matches(r, f.q, termLabels, concepts));
    const unphased = keep("phase");
    return {
      rows: keep(),
      phaseCounts: Object.fromEntries(PHASE_CHOICES.map(({ choice }) => [choice, unphased.filter((r) => phaseMatches(r, choice)).length])),
      statusCounts: tally(keep("status").map((r) => r.status_group)),
      setCounts: tally(keep("set").map(setOf)),
    };
  }, [sorted, filters, termLabels, concepts]);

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
  // Paging starts again from the first page whenever the filters change.
  const [pageState, setPageState] = useState({ key: "", shown: PAGE_SIZE });
  const shown = pageState.key === params.toString() ? pageState.shown : PAGE_SIZE;
  const showMore = () => setPageState({ key: params.toString(), shown: shown + PAGE_SIZE });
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
  const setOptions = [
    { value: "sclc", label: "Small cell lung cancer", count: setCounts.get("sclc") ?? 0 },
    { value: "other", label: "Other cancers", count: setCounts.get("other") ?? 0 },
  ];
  const present = new Set(index.studies.map((r) => r.status_group));
  const statusOptions = aggregates.status_order
    .filter((v) => present.has(v))
    .map((v) => ({ value: v, label: v, count: statusCounts.get(v) ?? 0 }));
  const chips: { key: string; value: string; label: string; kind: string }[] = [
    ...conceptIds.map((id) => ({ key: "concept", value: id, label: concepts.get(id)?.label ?? id, kind: "Eligibility mentions" })),
    ...termKeys.map((k) => ({ key: "term", value: k, label: termLabels.get(k) ?? k, kind: k.startsWith("drug:") ? "Drug" : "Topic" })),
    ...limitKeys.map((k) => ({ key: "limit", value: k, label: vocab.find((s) => s.param === "limit" && s.value === k)?.label ?? k, kind: "Eligibility limit" })),
    ...(sponsor ? [{ key: "sponsor", value: sponsor, label: index.studies.find((r) => r.sponsor_key === sponsor)?.sponsor ?? sponsor, kind: "Sponsor" }] : []),
    ...filters.overview.stages.map((v) => ({ key: "stage", value: v, label: STAGE_LABELS[v as Stage], kind: "Stage" })),
    ...filters.overview.lines.map((v) => ({ key: "line", value: v, label: LINE_LABELS[v as Line], kind: "Line of treatment" })),
    ...filters.overview.classes.map((v) => ({ key: "class", value: v, label: CLASS_LABELS[v as DrugClass], kind: "Drug class" })),
    ...filters.overview.years.map((v) => ({ key: "year", value: String(v), label: String(v), kind: "Start year" })),
    ...(filters.overview.wider ? [{ key: "wider", value: "1", label: "Including trials open to either stage or more than one line", kind: "Scope" }] : []),
  ];
  const sclcOnly = hasOverviewFilters(filters.overview);
  return (
    <div>
      <h1>Small cell lung cancer trials</h1>
      <p className="lead">
        ClinicalTrials.gov lists {aggregates.universe_count.toLocaleString("en-US")} studies of small cell lung cancer.
        This site includes {index.studies.length - otherCount === aggregates.universe_count ? "all of them" : `${(index.studies.length - otherCount).toLocaleString("en-US")} of them`}
        {otherCount > 0 && <>, plus {otherCount} studies of other cancers that test a treatment also studied in small cell lung cancer</>}.{" "}
        {enrichedCount} have an AI-written plain-language summary and structured eligibility.{" "}
        <Link to="/overview">See how these trials split up →</Link> ·{" "}
        <Link to="/condition-tree">See where small cell lung cancer fits among all registered trials →</Link>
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
        <FilterChips legend="Status" options={statusOptions} selected={statuses} onToggle={(v) => toggle("status", v)} />
        {otherCount > 0 && <FilterChips legend="Cancer" options={setOptions} selected={sets} onToggle={(v) => toggle("set", v)} />}
        <label className="checkbox">
          <input type="checkbox" checked={aiOnly} onChange={() => update((p) => (aiOnly ? p.delete("ai") : p.set("ai", "1")))} />
          Only studies with AI summaries
        </label>
        {chips.length > 0 && (
          <fieldset className="filter">
            <legend>Filtered by</legend>
            <ul className="chips">
              {sclcOnly && (
                <li>
                  <span className="chip chip-note">Small cell lung cancer only</span>
                </li>
              )}
              {chips.map((c) => (
                <li key={`${c.key}-${c.value}`}>
                  <button type="button" className="chip chip-remove" onClick={() => (c.key === "wider" ? update((p) => p.delete("wider")) : toggle(c.key, c.value))}>
                    {c.label} <span className="chip-kind">· {c.kind}</span> <span aria-hidden="true">×</span>
                    <span className="visually-hidden"> (remove filter)</span>
                  </button>
                </li>
              ))}
            </ul>
            {(conceptIds.length > 0 || limitKeys.length > 0) && (
              <p className="small muted filter-note">
                Eligibility filters only check the {enrichedCount} studies whose eligibility AI has structured; the
                other {(index.studies.length - enrichedCount).toLocaleString("en-US")} may also qualify.
              </p>
            )}
          </fieldset>
        )}
      </form>

      <p className="count" aria-live="polite">
        Showing {rows.length.toLocaleString("en-US")} of {index.studies.length.toLocaleString("en-US")}
      </p>
      {rows.length === 0 ? (
        <div className="empty">
          <p>No studies match these filters.</p>
          <button type="button" onClick={reset}>
            Reset filters
          </button>
        </div>
      ) : (
        <>
        <ul className="study-list">
          {rows.slice(0, shown).map((r) => (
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
        {rows.length > shown && (
          <p className="pager">
            Listing the first {shown.toLocaleString("en-US")} of {rows.length.toLocaleString("en-US")}.{" "}
            <button type="button" onClick={showMore}>
              Show {Math.min(PAGE_SIZE, rows.length - shown)} more
            </button>
          </p>
        )}
        </>
      )}
    </div>
  );
}
