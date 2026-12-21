import { AiLabel } from "./AiLabel";
import { useId } from "react";
import { Link } from "react-router-dom";
import type { AiEligibility, ConceptSummary, DisplayCriterion, Study } from "../data/types";
import { humanize, plural } from "../lib/format";

/**
 * Criteria are grouped by what they do, not by the registry heading they sat under: "No brain metastases" listed
 * as an inclusion criterion and "Brain metastases" listed as an exclusion both mean the same thing, so both show
 * as "Brain metastases" under "Who can't join". That makes double negatives impossible.
 */
const GROUPS = [
  { effect: "required", title: "Who can join" },
  { effect: "excluded", title: "Who can't join" },
] as const;

export type ConceptMap = Map<string, ConceptSummary>;

/** How each qualifier reads around the concept: most go before it, a few read as "history of X" or "X requiring treatment". */
const BEFORE: Record<string, string> = { history: "history of", clinically_significant: "clinically significant" };
const AFTER: Record<string, string> = { requiring_treatment: "requiring treatment" };

export function condition(c: DisplayCriterion): string {
  const before = c.qualifiers.filter((q) => !(q in AFTER)).map((q) => BEFORE[q] ?? q.replaceAll("_", " "));
  const after = c.qualifiers.filter((q) => q in AFTER).map((q) => AFTER[q]);
  const parts = [[...before, c.concept, ...after].join(" ")];
  if (c.operator) parts.push(`${c.operator} ${c.value ?? ""}${c.unit ? ` ${c.unit}` : ""}`.trim());
  if (c.time_window) parts.push(`(${c.time_window})`);
  const text = parts.join(" ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function ages(study: Study): string {
  const { minimum_age: min, maximum_age: max } = study.eligibility;
  if (min.raw && max.raw) return `${min.raw} to ${max.raw}`;
  if (min.raw) return `${min.raw} and older`;
  if (max.raw) return `Up to ${max.raw}`;
  return "No age limits given";
}

function ConceptLinks({ ids, concepts }: { ids: string[]; concepts?: ConceptMap }) {
  const uid = useId();
  if (!ids.length || !concepts) return null;
  return (
    <span className="criterion-concepts small">
      {ids.map((id) => {
        const c = concepts.get(id);
        if (!c) return null;
        return (
          <span key={id}>
            <Link className="concept-link" to={`/?concept=${encodeURIComponent(id)}`} aria-describedby={`${uid}-${id}`}>
              {c.label}
              {c.study_count > 1 && <span className="chip-count"> · {plural(c.study_count, "study", "studies")}</span>}
            </Link>
            <span id={`${uid}-${id}`} hidden>
              {c.definition}
            </span>
          </span>
        );
      })}
    </span>
  );
}

function Item({ c, concepts }: { c: DisplayCriterion; concepts?: ConceptMap }) {
  return (
    <>
      <span className="criterion-type">{humanize(c.type)}</span>
      <span className="criterion-concept">
        {condition(c)}
        {c.applies_to !== "all" && (
          <span className="criterion-scope small">
            {" "}
            · {c.applies_to === "other" ? "Only for some participants" : `Only for ${humanize(c.applies_to).toLowerCase()}`}
          </span>
        )}
      </span>
      <ConceptLinks ids={c.concept_ids} concepts={concepts} />
      <q className="criterion-source">{c.source_text}</q>
    </>
  );
}

/** Alternatives ("ECOG 0-1 or Karnofsky ≥ 70") are shown together: meeting any one is enough. */
function CriteriaList({ items, concepts }: { items: DisplayCriterion[]; concepts?: ConceptMap }) {
  const entries: (DisplayCriterion | DisplayCriterion[])[] = [];
  const groups = new Map<number, DisplayCriterion[]>();
  for (const c of items) {
    if (c.any_of_group === null) entries.push(c);
    else if (groups.has(c.any_of_group)) groups.get(c.any_of_group)!.push(c);
    else {
      const g = [c];
      groups.set(c.any_of_group, g);
      entries.push(g);
    }
  }
  return (
    <ul className="criteria">
      {entries.map((e, i) =>
        Array.isArray(e) && e.length > 1 ? (
          <li key={`g${i}`} className="criterion-group">
            <span className="criterion-type">Any one of</span>
            <ul className="criteria">
              {e.map((c, j) => (
                <li key={j}>
                  <Item c={c} concepts={concepts} />
                </li>
              ))}
            </ul>
          </li>
        ) : (
          <li key={i}>
            <Item c={Array.isArray(e) ? e[0] : e} concepts={concepts} />
          </li>
        ),
      )}
    </ul>
  );
}

export function Eligibility({ study, ai, concepts }: { study: Study; ai: AiEligibility | null | undefined; concepts?: ConceptMap }) {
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
            <AiLabel text="AI-extracted" /> Each criterion was pulled out of the registry text by{" "}
            {ai.provenance.model}; the quote shows the exact words it came from. Links under a criterion group it with the
            same requirement in other studies, however each study words it.
          </p>
          {GROUPS.map((g) => {
            const items = ai.criteria.filter((c) => c.effect === g.effect && !c.lines.some((l) => unsectioned.has(l)));
            return items.length ? (
              <section key={g.effect} aria-label={g.title}>
                <h3>{g.title}</h3>
                <CriteriaList items={items} concepts={concepts} />
              </section>
            ) : null;
          })}
          {ai.criteria.some((c) => c.lines.some((l) => unsectioned.has(l))) && (
            <section aria-label="Section not stated in the registry">
              <h3>Section not stated in the registry</h3>
              <p className="muted small">
                These lines aren't under an inclusion or exclusion heading in the record (common in older records). The AI
                read each as a requirement to join ("Who can join") or a reason someone can't ("Who can't join").
              </p>
              {GROUPS.map((g) => {
                const items = ai.criteria.filter((c) => c.effect === g.effect && c.lines.some((l) => unsectioned.has(l)));
                return items.length ? (
                  <div key={g.effect}>
                    <h4 className="subtle">Read as: {g.title.toLowerCase()}</h4>
                    <CriteriaList items={items} concepts={concepts} />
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
