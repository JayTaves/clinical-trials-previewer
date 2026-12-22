import { Link } from "react-router-dom";
import { listUrl } from "../data/keys";
import type { Intervention, Term } from "../data/types";
import { humanize, plural } from "../lib/format";

/** The study's interventions; each drug links to the other studies in this sample that use it. */
export function InterventionList({ interventions, terms }: { interventions: Intervention[]; terms: Term[] }) {
  const drugs = new Map(terms.filter((t) => t.kind === "drug" && t.intervention).map((t) => [t.intervention!, t]));
  if (!interventions.length) return <p className="muted">No interventions listed.</p>;
  return (
    <ul className="interventions">
      {interventions.map((i, n) => {
        // Keyed by position: the registry can list the same intervention twice.
        const drug = drugs.get(i.name);
        return (
          <li key={n}>
            <span className="criterion-type">{humanize(i.type)}</span> {i.name}
            {i.other_names.length > 0 && <span className="muted small"> (also {i.other_names.join(", ")})</span>}
            {drug && drug.other_count > 0 && (
              <>
                {" · "}
                <Link className="small" to={listUrl("term", drug.key)}>
                  {plural(drug.other_count, "other study", "other studies")}
                </Link>
              </>
            )}
          </li>
        );
      })}
    </ul>
  );
}
