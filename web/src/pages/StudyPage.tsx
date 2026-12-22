import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AiSummary } from "../components/AiSummary";
import { Eligibility } from "../components/Eligibility";
import { RelatedColumns } from "../components/RelatedColumns";
import { idLink } from "../data/idLinks";
import { StudySidebar } from "../components/StudySidebar";
import { HelpTip } from "../components/HelpTip";
import { InterventionList } from "../components/InterventionList";
import { TopicsTable } from "../components/TopicsTable";
import { fetchLive } from "../data/live";
import { loadAggregates, loadConceptMap, loadStudy, type ConceptMap } from "../data/load";
import type { Aggregates, EnrollmentBucket, ProcessedStudy, Study } from "../data/types";
import { humanize } from "../lib/format";

const NCT_PATTERN = /^NCT\d{8}$/;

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
  return {
    study, enrichment: null, terms: [], related: [], enrollment_bucket: bucketFor(study.enrollment.count, aggregates),
    sponsor_study_count: 0,
    in_universe: true, // unread: the not-small-cell notice is only for cached studies
    drug_classes: [], // unread: drug classes are shown only on the Overview page
  };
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
        const [aggregates, live] = await Promise.all([loadAggregates().catch(() => null), fetchLive(id)]);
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
  const [buckets, setBuckets] = useState<EnrollmentBucket[]>([]);
  useEffect(() => {
    let cancelled = false;
    loadAggregates()
      .then((a) => !cancelled && setBuckets(a.enrollment_buckets))
      .catch(() => undefined); // only the size graphic uses them
    return () => {
      cancelled = true;
    };
  }, []);
  useEffect(() => {
    if (!processed.enrichment?.eligibility) return;
    let cancelled = false;
    loadConceptMap()
      .then((m) => !cancelled && setConcepts(m))
      .catch(() => undefined); // concept links are optional
    return () => {
      cancelled = true;
    };
  }, [processed]);
  const { study, enrichment, related, terms } = processed;
  return (
    <article>
      <p className="back-link">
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
          This study isn't one of the small cell lung cancer studies cached on this site, so it's shown live from ClinicalTrials.gov. AI summaries,
          structured eligibility, tags and related studies are only available for cached studies.
        </p>
      )}
      {!live && !processed.in_universe && (
        <p className="notice" role="note">
          <strong>Not a small cell lung cancer study.</strong> Its conditions don't include small cell lung cancer;
          it's here because it tests a treatment that is also studied in small cell lung cancer. Counts on the overview
          and the study-size comparison cover small cell lung cancer studies only.
        </p>
      )}
      {study.status.stale && (
        <p className="notice" role="note">
          <strong>Status unknown:</strong> the sponsor hasn't confirmed this record in over two years
          {study.status.last_known ? ` (last known status: ${humanize(study.status.last_known)})` : ""}, so its dates
          and status may be out of date.
        </p>
      )}

      <div className="study-layout">
        <StudySidebar processed={processed} buckets={buckets} />
        <div>
          <AiSummary summary={enrichment?.summary} registrySummary={study.brief_summary} />

          <section aria-labelledby="treat-h">
            <h2 id="treat-h">What's being studied</h2>
            <InterventionList interventions={study.interventions} terms={terms} />
            {!live && (
              <>
                <div className="heading-row">
                  <h3>Topics</h3>
                  <HelpTip label="topics">
                    <p>
                      Condition terms the registry assigns from MeSH (the National Library of Medicine's vocabulary),
                      tags an AI assigned from this site's tag list, and keywords the sponsor listed. The evidence
                      column shows what each rests on; the last column links to other studies on this site with the
                      same topic.
                    </p>
                  </HelpTip>
                </div>
                <TopicsTable terms={terms} />
              </>
            )}
          </section>

          {study.detailed_description && (
            <section aria-labelledby="desc-h">
              <h2 id="desc-h">Detailed description</h2>
              <details open>
                <summary>Read the registry's detailed description</summary>
                <div className="prose">{study.detailed_description}</div>
              </details>
            </section>
          )}

          <section aria-labelledby="elig-h">
            <h2 id="elig-h">Eligibility</h2>
            <Eligibility study={study} ai={enrichment?.eligibility} concepts={concepts} />
          </section>

          {!live && (
            <section aria-labelledby="rel-h">
              <div className="heading-row">
                <h2 id="rel-h">Related studies</h2>
                <HelpTip label="related studies">
                  <p>
                    Other studies on this site with the same sponsor, a shared topic or drug, or similar
                    AI-extracted eligibility. "Earlier stage" studies are at an earlier phase than this one; "Further
                    along" studies are at a later phase. Studies related in several ways are listed first.
                  </p>
                </HelpTip>
              </div>
              {related.length ? <RelatedColumns related={related} /> : <p className="muted">No other cached studies are related to this one.</p>}
            </section>
          )}

          {study.secondary_ids.length > 0 && (
            <section aria-labelledby="ids-h">
              <div className="heading-row">
                <h2 id="ids-h">Other IDs</h2>
                <HelpTip label="other IDs">
                  <p>
                    The same study in other registries, its grant numbers, or the sponsor's own protocol number. IDs
                    from registries with a public record page are linked; sponsor and review-board codes have nowhere
                    to link to.
                  </p>
                </HelpTip>
              </div>
              <ul className="small">
                {study.secondary_ids.map((s) => {
                  const href = idLink(s);
                  return (
                    <li key={`${s.id}-${s.domain ?? ""}-${s.type ?? ""}`}>
                      {href ? (
                        <a href={href} target="_blank" rel="noreferrer">
                          {s.id}
                          <span className="visually-hidden"> (opens in a new tab)</span>
                        </a>
                      ) : (
                        s.id
                      )}
                      {s.domain || s.type ? <span className="muted"> ({s.domain ?? humanize(s.type)})</span> : null}
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
        </div>
      </div>
    </article>
  );
}
