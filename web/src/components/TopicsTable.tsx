import { Link } from "react-router-dom";
import { listUrl } from "../data/keys";
import type { Term } from "../data/types";
import { plural } from "../lib/format";
import { AiLabel } from "./AiLabel";

const SHOWN = 10;
/** Sponsor keywords first (including MeSH rows the sponsor also listed), then MeSH terms, then tags. */
const rank = (t: Term) => (t.sources.includes("keyword") ? 0 : t.kind === "condition" ? 1 : 2);

function Evidence({ t }: { t: Term }) {
  const notes = [
    ...(t.sources.includes("mesh") ? ["Registry MeSH term"] : []),
    ...(t.sources.includes("keyword") ? ["Keyword listed by the sponsor"] : []),
  ];
  if (t.sources.includes("treatment")) return <em>From the listed treatment “{t.evidence}”</em>;
  return (
    <em>
      {t.evidence && <>“{t.evidence}”</>}
      {t.evidence && notes.length > 0 && " · "}
      {notes.join(" · ")}
    </em>
  );
}

function Row({ t }: { t: Term }) {
  return (
    <tr>
      <th scope="row">
        {t.label} {t.sources.includes("tag") && <AiLabel text="AI tag" iconOnly />}
      </th>
      <td className="evidence">
        <Evidence t={t} />
      </td>
      <td className="count">
        {t.other_count > 0 ? (
          <Link to={listUrl("term", t.key)}>{plural(t.other_count, "other study", "other studies")}</Link>
        ) : (
          <span className="muted" title="No other study in this sample has this topic">No others</span>
        )}
      </td>
    </tr>
  );
}

function Table({ rows }: { rows: Term[] }) {
  return (
    <table className="topics">
      <thead>
        <tr>
          <th scope="col">Topic</th>
          <th scope="col">Evidence</th>
          <th scope="col" className="count">Other studies</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((t) => (
          <Row key={t.key} t={t} />
        ))}
      </tbody>
    </table>
  );
}

/** Registry MeSH terms, AI tags and registry keywords, with what each rests on and a link to studies sharing it. */
export function TopicsTable({ terms }: { terms: Term[] }) {
  const rows = terms
    .filter((t) => t.kind !== "drug")
    .sort((a, b) => rank(a) - rank(b) || a.label.localeCompare(b.label));
  if (!rows.length) return <p className="muted">No topics beyond small cell lung cancer itself.</p>;
  return (
    <>
      <Table rows={rows.slice(0, SHOWN)} />
      {rows.length > SHOWN && (
        <details>
          <summary>Show all {rows.length} topics</summary>
          <Table rows={rows.slice(SHOWN)} />
        </details>
      )}
    </>
  );
}
