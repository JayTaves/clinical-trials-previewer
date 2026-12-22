import { useState } from "react";
import type { AiEligibility, Study } from "../data/types";
import { humanize, plural } from "../lib/format";
import { AiLabel } from "./AiLabel";
import type { ConceptMap } from "../data/load";
import { CriteriaTable, limit, requirement } from "./eligibility/CriteriaTable";
import { groupCriteria, initiallyOpen, rowCount } from "./eligibility/group";
import { HelpTip } from "./HelpTip";

/**
 * Criteria are grouped by what they do, not by the registry heading they sat under: "No brain metastases" listed
 * as an inclusion criterion and "Brain metastases" listed as an exclusion both mean the same thing, so both show
 * as "Brain metastases" under "Who can't join". That makes double negatives impossible.
 */
const SECTIONS = [
  { effect: "required", title: "Who can join" },
  { effect: "excluded", title: "Who can't join" },
] as const;

/** The criterion as one line of text: qualifiers, concept, limit and time window. */
export function condition(c: Parameters<typeof requirement>[0]): string {
  return [requirement(c), limit(c), c.time_window ? `(${c.time_window})` : null].filter(Boolean).join(" ");
}

function ages(study: Study): string {
  const { minimum_age: min, maximum_age: max } = study.eligibility;
  if (min.raw && max.raw) return `${min.raw} to ${max.raw}`;
  if (min.raw) return `${min.raw} and older`;
  if (max.raw) return `Up to ${max.raw}`;
  return "No age limits given";
}

function Group({ id, label, children, open, onToggle, count }: {
  id: string; label: string; children: React.ReactNode; open: boolean; onToggle: (id: string, open: boolean) => void; count: number;
}) {
  return (
    <details className="crit-group" open={open} onToggle={(e) => onToggle(id, e.currentTarget.open)}>
      <summary>{`${label} · ${count}`}</summary>
      {children}
    </details>
  );
}


export function Eligibility({ study, ai, concepts }: { study: Study; ai: AiEligibility | null | undefined; concepts?: ConceptMap }) {
  const text = study.eligibility.criteria_text;
  const [wording, setWording] = useState<Set<string>>(new Set());
  const [open, setOpen] = useState<Set<string>>(() => {
    if (!ai) return new Set();
    const g = groupCriteria(ai.criteria, study);
    return initiallyOpen(SECTIONS.map((sec) => ({ effect: sec.effect, groups: g[sec.effect] })), rowCount(g.logistics));
  });
  const headline = (
    <dl className="kv">
      <dt>Ages</dt>
      <dd>{ages(study)}</dd>
      <dt>Sex</dt>
      <dd>{study.eligibility.sex ? humanize(study.eligibility.sex) : "Not stated"}</dd>
      <dt>Healthy volunteers</dt>
      <dd>{study.eligibility.healthy_volunteers === null ? "Not stated" : study.eligibility.healthy_volunteers ? "Accepted" : "Not accepted"}</dd>
    </dl>
  );
  if (!ai) {
    return (
      <div className="eligibility">
        {headline}
        {text ? (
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

  const grouped = groupCriteria(ai.criteria, study);
  const ids = [
    ...SECTIONS.flatMap((s) => grouped[s.effect].map((g) => `${s.effect}-${g.key}`)),
    ...(grouped.logistics.length ? ["logistics"] : []),
  ];
  const allOpen = ids.length > 0 && ids.every((id) => open.has(id));
  const toggle = (id: string, isOpen: boolean) =>
    setOpen((prev) => {
      if (prev.has(id) === isOpen) return prev;
      const next = new Set(prev);
      if (isOpen) next.add(id);
      else next.delete(id);
      return next;
    });
  const unsectioned = new Set(ai.unsectioned_lines);
  const unsectionedCount = ai.criteria.filter((c) => c.lines.some((l) => unsectioned.has(l))).length;

  return (
    <div className="eligibility">
      {headline}
      <div className="toolbar">
        <AiLabel text="AI-extracted" />
        <HelpTip label="AI-extracted criteria">
          <p>
            Each criterion was pulled out of the registry text by {ai.provenance.model}, and code checks it against the
            line it came from. Criteria are grouped by what they do ("Who can join" or "Who can't join") and by topic.
            Age and sex appear once, above, when the registry states them. A requirement's name, or the arrow link after
            it, opens the other studies with the same requirement, however each study words it.
          </p>
          {ai.cohort_count > 1 && <p>This study's criteria are listed per cohort; rules shared by every cohort are shown once.</p>}
        </HelpTip>
        <button type="button" className="link-button" onClick={() => setOpen(allOpen ? new Set() : new Set(ids))}>
          {allOpen ? "Collapse all" : "Expand all"}
        </button>
      </div>
      {unsectionedCount > 0 && (
        <p className="muted small">
          {plural(unsectionedCount, "criterion", "criteria")} had no inclusion or exclusion heading in the registry (common
          in older records), so the AI chose which list each belongs in.
        </p>
      )}
      {SECTIONS.map((s) => {
        const groups = grouped[s.effect];
        if (!groups.length) return null;
        const showWording = wording.has(s.effect);
        return (
          <section key={s.effect} aria-label={s.title}>
            <div className="heading-row">
              <h3>{s.title}</h3>
              <button
                type="button"
                className="link-button small"
                aria-pressed={showWording}
                onClick={() => setWording((w) => (w.has(s.effect) ? new Set([...w].filter((x) => x !== s.effect)) : new Set([...w, s.effect])))}
              >
                Show registry wording
              </button>
            </div>
            {groups.map((g) => {
              const id = `${s.effect}-${g.key}`;
              return (
                <Group key={id} id={id} label={g.label} count={rowCount(g.criteria)} open={open.has(id)} onToggle={toggle}>
                  <CriteriaTable criteria={g.criteria} wording={showWording} cohortCount={ai.cohort_count} concepts={concepts} />
                </Group>
              );
            })}
          </section>
        );
      })}
      {grouped.logistics.length > 0 && (
        <Group
          id="logistics"
          label="Consent and study logistics"
          count={rowCount(grouped.logistics)}
          open={open.has("logistics")}
          onToggle={toggle}
        >
          <CriteriaTable criteria={grouped.logistics} wording={wording.size > 0} cohortCount={ai.cohort_count} concepts={concepts} showEffect />
        </Group>
      )}
      {text && (
        <details>
          <summary>Original criteria text from the registry</summary>
          <div className="criteria-text">{text}</div>
        </details>
      )}
    </div>
  );
}
