import { useId, type ReactNode } from "react";
import { Link } from "react-router-dom";
import type { ConceptSummary, DisplayCriterion } from "../../data/types";
import { capitalize, plural } from "../../lib/format";
import { units } from "./group";

export type ConceptMap = Map<string, ConceptSummary>;

const OPS: Record<string, string> = { ">=": "≥", "<=": "≤", ">": ">", "<": "<", "=": "=" };
const BEFORE: Record<string, string> = { history: "history of", clinically_significant: "clinically significant" };
const AFTER: Record<string, string> = { requiring_treatment: "requiring treatment" };

/** The concept with its qualifiers: "Untreated brain metastases", "History of X requiring treatment". */
export function requirement(c: DisplayCriterion): string {
  const before = c.qualifiers.filter((q) => !(q in AFTER)).map((q) => BEFORE[q] ?? q.replaceAll("_", " "));
  const after = c.qualifiers.filter((q) => q in AFTER).map((q) => AFTER[q]);
  return capitalize([...before, c.concept, ...after].join(" "));
}

export function limit(c: DisplayCriterion): string | null {
  if (!c.operator) return null;
  return `${OPS[c.operator] ?? c.operator} ${c.value ?? ""}${c.unit ? ` ${c.unit}` : ""}`.trim();
}

/** Who a rule is for, in lowercase: "some participants", "women of childbearing potential"; null when it's everyone. */
function forWhom(c: DisplayCriterion): string | null {
  if (c.applies_to === "all") return null;
  return c.applies_to === "other" ? "some participants" : c.applies_to.replaceAll("_", " ").toLowerCase();
}

/** Cohort names, only when the row applies to some cohorts but not all of them. */
function cohortText(c: DisplayCriterion, count: number): string | null {
  if (count < 2 || !c.cohorts.length || c.cohorts.length === count) return null;
  return c.cohorts.join(", ");
}

const words = (s: string) => ` ${s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").split(" ").filter(Boolean).map((w) => (w.length > 3 ? w.replace(/s$/, "") : w)).join(" ")} `;

/** A requirement whose text already contains the concept's name ("ECOG performance status" → Performance status) is the link itself. */
function merges(text: string, label: string): boolean {
  return words(text).includes(words(label));
}

function ConceptLink({ id, concepts, children, className }: { id: string; concepts: ConceptMap; children?: ReactNode; className: string }) {
  const uid = useId();
  const c = concepts.get(id)!;
  const count = plural(c.study_count, "study", "studies");
  return (
    <>
      <Link className={className} to={`/?concept=${encodeURIComponent(id)}`} aria-describedby={uid} title={`${c.label}: ${count} in this sample`}>
        {children ?? c.label}
        <span className="visually-hidden"> · {count}</span>
      </Link>
      <span id={uid} hidden>
        {c.definition}
      </span>
    </>
  );
}

/** One requirement on one line: its name (a link when it names a concept), limit, and any narrower concept links. */
function What({ c, concepts, wording }: { c: DisplayCriterion; concepts?: ConceptMap; wording: boolean }) {
  const text = requirement(c);
  const l = limit(c);
  const ids = concepts ? c.concept_ids.filter((id) => concepts.has(id)) : [];
  const merged = ids.find((id) => merges(text, concepts!.get(id)!.label));
  return (
    <>
      <span className="criterion-concept">
        {merged ? <ConceptLink id={merged} concepts={concepts!} className="concept-link merged">{text}</ConceptLink> : text}
      </span>
      {l && <span className="criterion-limit"> {l}</span>}
      {ids.filter((id) => id !== merged).map((id) => (
        <span key={id}>
          {" "}
          <ConceptLink id={id} concepts={concepts!} className="concept-link concept-pill" />
        </span>
      ))}
      {wording && <q className="criterion-source">{c.source_text}</q>}
    </>
  );
}

const Meta = ({ children }: { children: ReactNode }) => (
  <span className="criterion-meta">
    <span aria-hidden="true"> · </span>
    {children}
  </span>
);

/** One line per requirement, no column headers; timing, who it's for and cohort appear only on rows that have them. */
export function CriteriaTable({ criteria, wording, cohortCount, concepts, showEffect = false }: {
  criteria: DisplayCriterion[];
  wording: boolean;
  cohortCount: number;
  concepts?: ConceptMap;
  showEffect?: boolean;
}) {
  return (
    <ul className="criteria-list">
      {units(criteria).map((unit, i) => {
        const first = unit[0];
        const cohort = cohortText(first, cohortCount);
        // A named cohort already says the row is for some participants.
        const who = cohort && first.applies_to === "other" ? null : forWhom(first);
        return (
          <li key={`${first.lines[0]}-${i}`} title={unit.map((c) => `“${c.source_text}”`).join(" / ")}>
            {showEffect && <span className={`criterion-rule ${first.effect}`}>{first.effect === "required" ? "Needed" : "Rules out"}</span>}
            {unit.length > 1 ? (
              <>
                <span className="criterion-type">Any one of: </span>
                {unit.map((c, j) => (
                  <span key={j} className="alternative">
                    {j > 0 && <span className="muted"> or </span>}
                    <What c={c} concepts={concepts} wording={wording} />
                  </span>
                ))}
              </>
            ) : (
              <What c={first} concepts={concepts} wording={wording} />
            )}
            {first.time_window && <Meta>{first.time_window}</Meta>}
            {who && <Meta>for {who}</Meta>}
            {cohort && <Meta>{cohort}</Meta>}
          </li>
        );
      })}
    </ul>
  );
}
