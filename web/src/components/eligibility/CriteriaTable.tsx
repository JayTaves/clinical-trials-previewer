import { useId } from "react";
import { Link } from "react-router-dom";
import type { ConceptSummary, DisplayCriterion } from "../../data/types";
import { humanize, plural } from "../../lib/format";
import { units } from "./group";

export type ConceptMap = Map<string, ConceptSummary>;

const OPS: Record<string, string> = { ">=": "≥", "<=": "≤", ">": ">", "<": "<", "=": "=" };
const BEFORE: Record<string, string> = { history: "history of", clinically_significant: "clinically significant" };
const AFTER: Record<string, string> = { requiring_treatment: "requiring treatment" };

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** The concept with its qualifiers: "Untreated brain metastases", "History of X requiring treatment". */
export function requirement(c: DisplayCriterion): string {
  const before = c.qualifiers.filter((q) => !(q in AFTER)).map((q) => BEFORE[q] ?? q.replaceAll("_", " "));
  const after = c.qualifiers.filter((q) => q in AFTER).map((q) => AFTER[q]);
  return capital([...before, c.concept, ...after].join(" "));
}

export function limit(c: DisplayCriterion): string | null {
  if (!c.operator) return null;
  return `${OPS[c.operator] ?? c.operator} ${c.value ?? ""}${c.unit ? ` ${c.unit}` : ""}`.trim();
}

function forWhom(c: DisplayCriterion): string | null {
  if (c.applies_to === "all") return null;
  return c.applies_to === "other" ? "Some participants" : capital(humanize(c.applies_to).toLowerCase());
}

function cohortText(c: DisplayCriterion, count: number): string {
  if (count > 1 && c.cohorts.length === count) return `All ${count} cohorts`;
  return c.cohorts.join(", ") || "Not stated";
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

function What({ c, concepts, wording, withLimit }: { c: DisplayCriterion; concepts?: ConceptMap; wording: boolean; withLimit?: boolean }) {
  const l = withLimit ? limit(c) : null;
  return (
    <>
      <span className="criterion-concept">
        {requirement(c)}
        {l && ` ${l}`}
      </span>
      <ConceptLinks ids={c.concept_ids} concepts={concepts} />
      {wording && <q className="criterion-source">{c.source_text}</q>}
    </>
  );
}

/** One compact table per group; columns no row uses are left out. Either/or alternatives share one row. */
export function CriteriaTable({ criteria, lab = false, wording, cohortCount, concepts, showEffect = false }: {
  criteria: DisplayCriterion[];
  lab?: boolean;
  wording: boolean;
  cohortCount: number;
  concepts?: ConceptMap;
  showEffect?: boolean;
}) {
  const rows = units(criteria);
  const has = {
    limit: criteria.some((c) => c.operator),
    when: criteria.some((c) => c.time_window),
    for: criteria.some((c) => c.applies_to !== "all"),
    cohort: cohortCount > 1,
  };
  return (
    <table className="criteria-table">
      <thead>
        <tr>
          <th scope="col">{lab ? "Test" : "Requirement"}</th>
          {showEffect && <th scope="col">Rule</th>}
          {has.limit && <th scope="col">Limit</th>}
          {has.when && <th scope="col">When</th>}
          {has.for && <th scope="col">For</th>}
          {has.cohort && <th scope="col">Cohort</th>}
        </tr>
      </thead>
      <tbody>
        {rows.map((unit, i) => {
          const first = unit[0];
          const alternatives = unit.length > 1;
          return (
            <tr key={`${first.lines[0]}-${i}`} title={unit.map((c) => `“${c.source_text}”`).join(" / ")}>
              <td>
                {alternatives ? (
                  <>
                    <span className="criterion-type">Any one of</span>
                    <ul className="alternatives">
                      {unit.map((c, j) => (
                        <li key={j}>
                          <What c={c} concepts={concepts} wording={wording} withLimit />
                        </li>
                      ))}
                    </ul>
                  </>
                ) : (
                  <What c={first} concepts={concepts} wording={wording} />
                )}
              </td>
              {showEffect && <td>{first.effect === "required" ? "Needed to join" : "Rules someone out"}</td>}
              {has.limit && <td>{alternatives ? "" : limit(first) ?? ""}</td>}
              {has.when && <td>{first.time_window ?? ""}</td>}
              {has.for && <td>{forWhom(first) ?? ""}</td>}
              {has.cohort && <td>{cohortText(first, cohortCount)}</td>}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
