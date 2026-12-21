import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { listUrl, sponsorKey } from "../data/keys";
import type { EnrollmentBucket, ProcessedStudy } from "../data/types";
import { humanize, plural } from "../lib/format";
import { HelpTip } from "./HelpTip";
import { PHASE_STEPS, PhaseTrack } from "./PhaseTrack";
import { SizeBuckets } from "./SizeBuckets";
import { StatusTimeline } from "./StatusTimeline";

function Item({ title, help, children }: { title: string; help?: ReactNode; children: ReactNode }) {
  return (
    <section className="sidebar-item" aria-label={title}>
      <div className="sidebar-head">
        <h3>{title}</h3>
        {help && <HelpTip label={title.toLowerCase()}>{help}</HelpTip>}
      </div>
      {children}
    </section>
  );
}

/** Phase, timeline, size, sponsor and design: the facts a reader checks first, kept in view while scrolling. */
export function StudySidebar({ processed, buckets, today }: { processed: ProcessedStudy; buckets: EnrollmentBucket[]; today?: Date }) {
  const { study } = processed;
  const design = study.design;
  const sponsor = study.lead_sponsor?.name ?? null;
  const key = sponsorKey(sponsor);
  return (
    <aside className="study-sidebar" aria-labelledby="key-facts-h">
      <h2 id="key-facts-h" className="visually-hidden">Key facts</h2>
      <Item
        title="Phase"
        help={
          <>
            {PHASE_STEPS.map((s) => (
              <p key={s.key}>
                <strong>{s.key === "EARLY_PHASE1" ? "Early Phase 1" : `Phase ${s.short}`}:</strong> {s.help}
              </p>
            ))}
            <p>Device, radiation, behavioral and observational studies usually have no phase.</p>
          </>
        }
      >
        <PhaseTrack phase={study.phase} />
      </Item>
      <Item title="Timeline" help={<p>Key dates from the registry, in order. Dashed parts are estimated dates; the Today marker shows what is past and what is still to come.</p>}>
        <StatusTimeline study={study} today={today} />
      </Item>
      <section className="sidebar-item" aria-label="Size">
        <SizeBuckets
          enrollment={study.enrollment}
          bucket={processed.enrollment_bucket}
          buckets={buckets}
          help={
            <p>
              Participants, compared with all small cell lung cancer studies on ClinicalTrials.gov, split into four
              equal-sized groups. An estimated count is the sponsor's target, not who has joined.
            </p>
          }
        />
      </section>
      <Item title="Who runs it" help={<p>The lead sponsor is responsible for the study. Collaborators help fund or run it.</p>}>
        {sponsor && key && processed.sponsor_study_count > 1 ? (
          <p>
            <Link to={listUrl("sponsor", key)}>{sponsor}</Link>
            <br />
            <span className="small muted">{plural(processed.sponsor_study_count, "study", "studies")} in this sample</span>
          </p>
        ) : (
          <p>{sponsor ?? "Not stated"}</p>
        )}
        {study.collaborators.length > 0 && <p className="small muted">With {study.collaborators.join(", ")}</p>}
        <p className="small">
          {study.locations.site_count
            ? `${plural(study.locations.site_count, "site")} in ${study.locations.countries.join(", ") || "unlisted countries"}`
            : "No sites listed"}
        </p>
      </Item>
      <Item title="Design">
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
      </Item>
    </aside>
  );
}
