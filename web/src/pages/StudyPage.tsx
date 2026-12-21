import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AiSummary } from "../components/AiSummary";
import { Eligibility, type ConceptMap } from "../components/Eligibility";
import { PhaseTrack } from "../components/PhaseTrack";
import { RelatedPopover } from "../components/RelatedPopover";
import { SizeBadge } from "../components/SizeBadge";
import { StatusTimeline } from "../components/StatusTimeline";
import { TermChips } from "../components/TermChips";
import { fetchLive } from "../data/live";
import { loadAggregates, loadConcepts, loadStudy } from "../data/load";
import type { Aggregates, ProcessedStudy, Study } from "../data/types";
import { humanize, plural } from "../lib/format";

export const NCT_PATTERN = /^NCT\d{8}$/;

type State =
  | { kind: "loading" }
  | { kind: "invalid" }
  | { kind: "not_found" }
  | { kind: "error"; message: string }
  | { kind: "ready"; processed: ProcessedStudy; live: boolean };

function bucketFor(count: number | null, aggregates: Aggregates | null): string | null {
  if (count === null || !aggregates) return null;
  return aggregates.enrollment_buckets.find((b) => count >= b.min && (b.max === null || count <= b.max))?.label ?? null;
}

/** A live study shown with the same layout as a cached one, minus what only the pipeline produces. */
function asProcessed(study: Study, aggregates: Aggregates | null): ProcessedStudy {
  return { study, enrichment: null, terms: [], related: [], enrollment_bucket: bucketFor(study.enrollment.count, aggregates) };
}

export function StudyPage() {
  const { nct = "" } = useParams();
  const id = nct.trim().toUpperCase();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    const set = (s: State) => !cancelled && setState(s);
    if (!NCT_PATTERN.test(id)) {
      set({ kind: "invalid" });
      return;
    }
    set({ kind: "loading" });
    (async () => {
      try {
        const cached = await loadStudy(id);
        if (cached) return set({ kind: "ready", processed: cached, live: false });
        const aggregates = await loadAggregates().catch(() => null);
        const live = await fetchLive(id);
        if (live.kind === "ok") set({ kind: "ready", processed: asProcessed(live.study, aggregates), live: true });
        else if (live.kind === "not_found") set({ kind: "not_found" });
        else set({ kind: "error", message: live.message });
      } catch (e) {
        set({ kind: "error", message: e instanceof Error ? e.message : String(e) });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [id]);

  useEffect(() => {
    document.title = state.kind === "ready" ? `${state.processed.study.brief_title} · ${id}` : `${id} · Clinical Trials Previewer`;
  }, [state, id]);

  if (state.kind === "loading") return <p role="status">Loading {id}…</p>;
  if (state.kind === "invalid")
    return (
      <Message title="That isn't a valid study ID">
        ClinicalTrials.gov IDs look like <code>NCT01234567</code>: “NCT” followed by eight digits.
      </Message>
    );
  if (state.kind === "not_found")
    return <Message title={`No study ${id} on ClinicalTrials.gov`}>Check the ID and try again.</Message>;
  if (state.kind === "error") return <Message title={`Couldn't load ${id}`}>{state.message}</Message>;
  return <StudyView processed={state.processed} live={state.live} />;
}

function Message({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="message" role="alert">
      <h1>{title}</h1>
      <p>{children}</p>
      <p>
        <Link to="/">Back to all studies</Link>
      </p>
    </div>
  );
}

export function StudyView({ processed, live }: { processed: ProcessedStudy; live: boolean }) {
  const [concepts, setConcepts] = useState<ConceptMap | undefined>(undefined);
  useEffect(() => {
    if (!processed.enrichment?.eligibility) return;
    let cancelled = false;
    loadConcepts()
      .then((f) => !cancelled && setConcepts(new Map(f.concepts.map((c) => [c.id, c]))))
      .catch(() => undefined); // concept links are optional
    return () => {
      cancelled = true;
    };
  }, [processed]);
  const { study, enrichment, related, terms } = processed;
  const bySponsor = related.filter((r) => r.relation === "same_sponsor");
  const byEligibility = related.filter((r) => r.relation === "similar_eligibility");
  const design = study.design;
  return (
    <article className="study">
      <p>
        <Link to="/">← All studies</Link>
      </p>
      <header className="study-header">
        <p className="eyebrow">
          {study.nct_id}
          {study.acronym ? ` · ${study.acronym}` : ""}
        </p>
        <h1>{study.brief_title}</h1>
        {study.official_title && study.official_title !== study.brief_title && (
          <p className="muted official-title">{study.official_title}</p>
        )}
        <p className="badges">
          <span className="badge">{study.phase.label}</span> <span className={`badge status-${study.status.group.replaceAll(/\W+/g, "-").toLowerCase()}`}>{study.status.label}</span>{" "}
          <a href={study.url}>Official record on ClinicalTrials.gov</a>
        </p>
      </header>

      {live && (
        <p className="notice" role="note">
          This study isn't in this site's cached sample, so it's shown live from ClinicalTrials.gov. AI summaries,
          structured eligibility, tags and related studies are only available for cached studies.
        </p>
      )}
      {study.status.stale && (
        <p className="notice" role="note">
          <strong>Status unknown:</strong> the sponsor hasn't confirmed this record in over two years
          {study.status.last_known ? ` (last known status: ${humanize(study.status.last_known)})` : ""}, so its dates
          and status may be out of date.
        </p>
      )}

      {!live && <AiSummary summary={enrichment?.summary} />}

      <section className="glance" aria-labelledby="glance-h">
        <h2 id="glance-h">At a glance</h2>
        <div className="glance-grid">
          <div className="card">
            <h3>Phase</h3>
            <PhaseTrack phase={study.phase} />
          </div>
          <div className="card">
            <h3>Timeline</h3>
            <StatusTimeline study={study} />
          </div>
          <div className="card">
            <h3>Size</h3>
            <SizeBadge enrollment={study.enrollment} bucket={processed.enrollment_bucket} />
          </div>
          <div className="card">
            <h3>Who runs it</h3>
            <p>{study.lead_sponsor?.name ?? "Not stated"}</p>
            {study.collaborators.length > 0 && <p className="small muted">With {study.collaborators.join(", ")}</p>}
            <p className="small">
              {study.locations.site_count
                ? `${plural(study.locations.site_count, "site")} in ${study.locations.countries.join(", ") || "unlisted countries"}`
                : "No sites listed"}
            </p>
          </div>
          <div className="card">
            <h3>Design</h3>
            <dl className="kv small">
              <dt>Type</dt>
              <dd>{humanize(study.study_type)}</dd>
              {design.primary_purpose && (
                <>
                  <dt>Purpose</dt>
                  <dd>{humanize(design.primary_purpose)}</dd>
                </>
              )}
              {design.allocation && (
                <>
                  <dt>Allocation</dt>
                  <dd>{humanize(design.allocation)}</dd>
                </>
              )}
              {design.masking && (
                <>
                  <dt>Masking</dt>
                  <dd>{humanize(design.masking)}</dd>
                </>
              )}
              {design.observational_model && (
                <>
                  <dt>Model</dt>
                  <dd>{humanize(design.observational_model)}</dd>
                </>
              )}
            </dl>
          </div>
        </div>
      </section>

      <section aria-labelledby="treat-h">
        <h2 id="treat-h">What's being studied</h2>
        <ul className="interventions">
          {study.interventions.map((i) => (
            <li key={`${i.type}-${i.name}`}>
              <span className="criterion-type">{humanize(i.type)}</span> {i.name}
              {i.other_names.length > 0 && <span className="muted small"> (also {i.other_names.join(", ")})</span>}
            </li>
          ))}
        </ul>
        {!live && (
          <>
            <h3>Topics</h3>
            <p className="muted small">MeSH terms from the registry, and AI-assigned tags. A number means other cached studies share it.</p>
            <TermChips terms={terms} related={related} />
          </>
        )}
        {enrichment?.tags && enrichment.tags.tags.length > 0 && (
          <details>
            <summary>Why these AI tags?</summary>
            <ul className="small">
              {enrichment.tags.tags.map((t) => (
                <li key={t.id}>
                  <strong>{t.label}</strong>: <q>{t.evidence_text}</q>
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      {study.brief_summary && (
        <section aria-labelledby="desc-h">
          <h2 id="desc-h">Registry description</h2>
          <div className="prose">{study.brief_summary}</div>
          {study.detailed_description && (
            <details>
              <summary>Detailed description</summary>
              <div className="prose">{study.detailed_description}</div>
            </details>
          )}
        </section>
      )}

      <section aria-labelledby="elig-h">
        <h2 id="elig-h">Eligibility</h2>
        <Eligibility study={study} ai={enrichment?.eligibility} concepts={concepts} />
      </section>

      {!live && (
        <section aria-labelledby="rel-h">
          <h2 id="rel-h">Related studies</h2>
          {bySponsor.length || byEligibility.length ? (
            <ul className="chips">
              {bySponsor.length > 0 && (
                <li>
                  <RelatedPopover label="Same sponsor" title={`Other studies led by ${study.lead_sponsor?.name}`} links={bySponsor} />
                </li>
              )}
              {byEligibility.length > 0 && (
                <li>
                  <RelatedPopover label="Similar eligibility" title="Studies with overlapping AI-extracted criteria" links={byEligibility} />
                </li>
              )}
            </ul>
          ) : (
            <p className="muted">No other cached studies share this sponsor or eligibility criteria.</p>
          )}
        </section>
      )}

      {study.secondary_ids.length > 0 && (
        <section aria-labelledby="ids-h">
          <h2 id="ids-h">Other IDs</h2>
          <p className="muted small">The same study in other registries, or the sponsor's own protocol number.</p>
          <ul className="small">
            {study.secondary_ids.map((s) => (
              <li key={`${s.id}-${s.domain ?? ""}-${s.type ?? ""}`}>
                {s.id}
                {s.domain || s.type ? <span className="muted"> ({s.domain ?? humanize(s.type)})</span> : null}
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}
