import { Link } from "react-router-dom";
import { rankRelated, type RankedStudy } from "../data/related";
import type { Related } from "../data/types";

function List({ studies }: { studies: RankedStudy[] }) {
  return (
    <ul className="related-list">
      {studies.map((s) => (
        <li key={s.nct_id}>
          <Link to={`/study/${s.nct_id}`}>{s.title}</Link>
          <span className="small muted">
            {" "}
            {s.phase_label} · {s.status_label}
          </span>
          <span className="related-why small">
            {s.reasons.slice(0, 2).join("; ")}
            {s.reasons.length > 2 && `; and ${s.reasons.length - 2} more`}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Related studies earlier in development and further along, side by side; the rest in a disclosure. */
export function RelatedColumns({ related }: { related: Related[] }) {
  const { earlier, further, other } = rankRelated(related);
  return (
    <>
      <div className="related-columns">
        <section aria-labelledby="rel-earlier">
          <h3 id="rel-earlier">Earlier stage</h3>
          {earlier.length ? <List studies={earlier} /> : <p className="muted small">No earlier-stage studies in this sample are related.</p>}
        </section>
        <section aria-labelledby="rel-further">
          <h3 id="rel-further">Further along</h3>
          {further.length ? <List studies={further} /> : <p className="muted small">No further-along studies in this sample are related.</p>}
        </section>
      </div>
      {other.length > 0 && (
        <details>
          <summary>More related studies ({other.length})</summary>
          <List studies={other} />
        </details>
      )}
    </>
  );
}
