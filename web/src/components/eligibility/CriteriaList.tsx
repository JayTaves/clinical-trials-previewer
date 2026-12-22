import { useId, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { listUrl } from "../../data/keys";
import type { ConceptMap } from "../../data/load";
import type { DisplayCriterion } from "../../data/types";
import { capitalize, plural } from "../../lib/format";
import { Sparkle } from "../AiLabel";
import { units } from "./group";

const OPS: Record<string, string> = { ">=": "≥", "<=": "≤" };
const BEFORE: Record<string, string> = { history: "history of", clinically_significant: "clinically significant" };
const AFTER: Record<string, string> = { requiring_treatment: "requiring treatment" };

/** The concept with its qualifiers: "Untreated brain metastases", "History of X requiring treatment". */
function requirement(c: DisplayCriterion): string {
  const before = c.qualifiers.filter((q) => !(q in AFTER)).map((q) => BEFORE[q] ?? q.replaceAll("_", " "));
  const after = c.qualifiers.filter((q) => q in AFTER).map((q) => AFTER[q]);
  return capitalize([...before, c.concept, ...after].join(" "));
}

function limit(c: DisplayCriterion): string | null {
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
      <Link className={className} to={listUrl("concept", id)} aria-describedby={uid} title={`${c.label}: ${count} in this sample`}>
        {children ?? c.label}
        <span className="visually-hidden"> · {count}</span>
      </Link>
      <span id={uid} hidden>
        {c.definition}
      </span>
    </>
  );
}

/** The concepts a requirement links to, and the one its own text names (that one is the requirement's link). */
function linked(c: DisplayCriterion, concepts?: ConceptMap) {
  const ids = concepts ? c.concept_ids.filter((id) => concepts.has(id)) : [];
  return { ids, merged: ids.find((id) => merges(requirement(c), concepts!.get(id)!.label)) };
}

/** One requirement on one line: its name (a link when it names a concept), limit, and any narrower concept links. */
function What({ c, concepts }: { c: DisplayCriterion; concepts?: ConceptMap }) {
  const text = requirement(c);
  const l = limit(c);
  const { ids, merged } = linked(c, concepts);
  return (
    <>
      <span className="criterion-concept">
        {merged ? <ConceptLink id={merged} concepts={concepts!} className="concept-link">{text}</ConceptLink> : text}
      </span>
      {l && <span className="criterion-limit"> {l}</span>}
      {ids.filter((id) => id !== merged).map((id) => (
        <span key={id}>
          {" "}
          <ConceptLink id={id} concepts={concepts!} className="concept-link concept-pill" />
        </span>
      ))}
    </>
  );
}

/** How many other studies share a one-requirement row's concept: the one its text names, else its first link. */
function others(unit: DisplayCriterion[], concepts?: ConceptMap): number {
  if (unit.length > 1 || !concepts) return 0;
  const { ids, merged } = linked(unit[0], concepts);
  const id = merged ?? ids[0];
  return id ? concepts.get(id)!.study_count - 1 : 0; // the count includes this study
}

/** One row: an AI star that opens the registry wording it was read from, the requirement, and its count. */
function Row({ unit, wording, cohortCount, concepts, showEffect }: {
  unit: DisplayCriterion[];
  wording: boolean;
  cohortCount: number;
  concepts?: ConceptMap;
  showEffect: boolean;
}) {
  const [opened, setOpened] = useState<boolean | null>(null); // null: follow "Show registry wording"
  const [shownFor, setShownFor] = useState(wording);
  if (shownFor !== wording) {
    setShownFor(wording); // the page-wide toggle resets each row's own choice
    setOpened(null);
  }
  const open = opened ?? wording;
  const quoteId = useId();
  const first = unit[0];
  const cohort = cohortText(first, cohortCount);
  // A named cohort already says the row is for some participants.
  const who = cohort && first.applies_to === "other" ? null : forWhom(first);
  const count = others(unit, concepts);
  const quotes = [...new Set(unit.map((c) => c.source_text))];
  return (
    <li>
      <div className="criterion-line">
        <button type="button" className="criterion-star" aria-label="Registry wording" aria-expanded={open}
          aria-controls={open ? quoteId : undefined} title={open ? "Hide the registry's wording" : "Show the registry wording this was read from"}
          onClick={() => setOpened(!open)}>
          <Sparkle />
        </button>
        <span className="criterion-body">
          {showEffect && <span className="criterion-rule">{first.effect === "required" ? "Needed" : "Rules out"}</span>}
          {unit.length > 1 ? (
            <>
              <span className="criterion-type">Any one of: </span>
              {unit.map((c, j) => (
                <span key={j}>
                  {j > 0 && <span className="muted"> or </span>}
                  <What c={c} concepts={concepts} />
                </span>
              ))}
            </>
          ) : (
            <What c={first} concepts={concepts} />
          )}
          {first.time_window && <Meta>{first.time_window}</Meta>}
          {who && <Meta>for {who}</Meta>}
          {cohort && <Meta>{cohort}</Meta>}
        </span>
        {count > 0 && <span className="criterion-others"> {plural(count, "other study", "other studies")}</span>}
      </div>
      {open && (
        <div id={quoteId} className="criterion-source">
          {quotes.map((q) => <q key={q}>{q}</q>)}
        </div>
      )}
    </li>
  );
}

const Meta = ({ children }: { children: ReactNode }) => (
  <span className="criterion-meta">
    <span aria-hidden="true"> · </span>
    {children}
  </span>
);

/** One line per requirement, no column headers; timing, who it's for, cohort and the count appear only on rows that have them. */
export function CriteriaList({ criteria, wording, cohortCount, concepts, showEffect = false }: {
  criteria: DisplayCriterion[];
  wording: boolean;
  cohortCount: number;
  concepts?: ConceptMap;
  showEffect?: boolean;
}) {
  return (
    <ul className="criteria-list">
      {units(criteria).map((unit, i) => (
        <Row key={`${unit[0].lines[0]}-${i}`} unit={unit} wording={wording} cohortCount={cohortCount} concepts={concepts} showEffect={showEffect} />
      ))}
    </ul>
  );
}
