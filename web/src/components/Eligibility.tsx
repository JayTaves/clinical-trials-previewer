import type { AiEligibility, Criterion, Study } from "../data/types";
import { humanize } from "../lib/format";

const SECTIONS = [
  { key: "inclusion", title: "Who can join" },
  { key: "exclusion", title: "Who can't join" },
] as const;

/**
 * The extractor can say "no" three ways (section, negated, operator "absent") and uses them inconsistently;
 * under "Who can't join" a negated concept is almost always already the excluding condition. So: show "No"
 * only for inclusion criteria that require something to be absent. The quote below stays the ground truth.
 */
export function readsAsAbsent(c: Criterion): boolean {
  return c.section === "inclusion" && (c.negated || c.operator === "absent");
}

export function condition(c: Criterion): string {
  const parts = [readsAsAbsent(c) ? `No ${c.concept}` : c.concept];
  if (c.operator && c.operator !== "present" && c.operator !== "absent") {
    parts.push(`${c.operator} ${c.value ?? ""}${c.unit ? ` ${c.unit}` : ""}`.trim());
  }
  if (c.time_window) parts.push(`(${c.time_window})`);
  return parts.join(" ");
}

function ages(study: Study): string {
  const { minimum_age: min, maximum_age: max } = study.eligibility;
  if (min.raw && max.raw) return `${min.raw} to ${max.raw}`;
  if (min.raw) return `${min.raw} and older`;
  if (max.raw) return `Up to ${max.raw}`;
  return "No age limits given";
}

function CriteriaList({ items }: { items: Criterion[] }) {
  return (
    <ul className="criteria">
      {items.map((c, i) => (
        <li key={`${c.line}-${i}`}>
          <span className="criterion-type">{humanize(c.type)}</span>
          <span className="criterion-concept">{condition(c)}</span>
          <q className="criterion-source">{c.source_text}</q>
        </li>
      ))}
    </ul>
  );
}

export function Eligibility({ study, ai }: { study: Study; ai: AiEligibility | null | undefined }) {
  const text = study.eligibility.criteria_text;
  const unsectioned = new Set(ai?.unsectioned_lines ?? []);
  return (
    <div className="eligibility">
      <dl className="kv">
        <dt>Ages</dt>
        <dd>{ages(study)}</dd>
        <dt>Sex</dt>
        <dd>{study.eligibility.sex ? humanize(study.eligibility.sex) : "Not stated"}</dd>
        <dt>Healthy volunteers</dt>
        <dd>
          {study.eligibility.healthy_volunteers === null ? "Not stated" : study.eligibility.healthy_volunteers ? "Accepted" : "Not accepted"}
        </dd>
      </dl>
      {ai ? (
        <>
          <p className="small">
            <span className="badge badge-ai">AI-extracted</span> Each criterion was pulled out of the registry text by{" "}
            {ai.provenance.model}; the quote shows the exact words it came from.
          </p>
          {SECTIONS.map((s) => {
            const items = ai.criteria.filter((c) => c.section === s.key && !unsectioned.has(c.line));
            return items.length ? (
              <section key={s.key} aria-label={s.title}>
                <h3>{s.title}</h3>
                <CriteriaList items={items} />
              </section>
            ) : null;
          })}
          {ai.criteria.some((c) => unsectioned.has(c.line)) && (
            <section aria-label="Section not stated in the registry">
              <h3>Section not stated in the registry</h3>
              <p className="muted small">
                These lines aren't under an inclusion or exclusion heading in the record (common in older records). The AI
                read each as a requirement to join ("Who can join") or a reason someone can't ("Who can't join").
              </p>
              {SECTIONS.map((s) => {
                const items = ai.criteria.filter((c) => c.section === s.key && unsectioned.has(c.line));
                return items.length ? (
                  <div key={s.key}>
                    <h4 className="subtle">Read as: {s.title.toLowerCase()}</h4>
                    <CriteriaList items={items} />
                  </div>
                ) : null;
              })}
            </section>
          )}
          {text && (
            <details>
              <summary>Original criteria text from the registry</summary>
              <div className="criteria-text">{text}</div>
            </details>
          )}
        </>
      ) : text ? (
        <>
          <p className="muted small">Structured criteria aren't available for this study; this is the registry's text.</p>
          <div className="criteria-text">{text}</div>
        </>
      ) : (
        <p className="muted">The registry gives no eligibility criteria.</p>
      )}
    </div>
  );
}
