import { useId, useRef, useState, type KeyboardEvent } from "react";
import { Link } from "react-router-dom";
import { CLASS_LABELS, classHistory, listHref, type DrugClass } from "../../data/overview";
import { binYears, type Group } from "./binYears";
import type { IndexRow } from "../../data/types";
import { plural } from "../../lib/format";

/** Small multiples: one row per drug class, bars per start year, each row on its own scale (its maximum is labelled). */
export function DrugHistoryChart({ rows }: { rows: IndexRow[] }) {
  const history = classHistory(rows);
  const h = binYears(history);
  const [readout, setReadout] = useState<string | null>(null);
  const [table, setTable] = useState(false);
  const headingId = useId();
  const [thisYear] = useState(() => new Date().getFullYear());
  const totalMax = Math.max(0, ...h.total);

  return (
    <section className="chart" aria-labelledby={headingId}>
      <h2 id={headingId}>What the trials test, by start year</h2>
      <p className="chart-question">
        <strong>Question:</strong> Which kinds of treatment are trials testing, and how has that changed over time?
      </p>
      <p className="chart-intro">
        How many studies starting each year test each kind of treatment. Each row has its own scale, so read a row's
        shape, not its height against other rows. Select a bar to see those studies.
      </p>
      <div className="history" role="group" aria-label="Drug classes by start year">
        <p className="history-readout" aria-hidden="true">{readout ?? "\u00a0"}</p>
        <HistoryRow label="All studies" counts={h.total} max={totalMax} groups={h.groups} total
          href={(i) => listHref({ years: h.groups[i].years })} onHover={setReadout} />
        {h.byClass.map((c) => (
          <HistoryRow key={c.cls} cls={c.cls} label={CLASS_LABELS[c.cls]} counts={c.counts} max={c.max} groups={h.groups}
            href={(i) => listHref({ classes: [c.cls], years: h.groups[i].years })} onHover={setReadout} />
        ))}
        <div className="history-axis" aria-hidden="true">
          <span className="history-label" />
          <span className="history-track">
            {h.groups.map((g) => (
              <span key={g.label} className="history-tick">{g.years.some((y) => y % 10 === 0) ? g.years.find((y) => y % 10 === 0) : ""}</span>
            ))}
          </span>
        </div>
      </div>
      <p className="small chart-note">Start year not stated: {plural(history.missingYear, "study", "studies")}</p>
      <p className="small chart-note">
        ClinicalTrials.gov began in 2000; earlier years show only studies registered later. {thisYear} is not over yet,
        and later years hold studies that have not started.
      </p>

      <button type="button" className="table-toggle" aria-expanded={table} onClick={() => setTable(!table)}>
        {table ? "Hide table" : "Show as table"}
      </button>
      {table && (
        <div className="table-scroll">
          <table className="chart-table">
            <caption>Drug classes by start year</caption>
            <thead>
              <tr>
                <th scope="col">Class</th>
                {h.groups.map((g) => <th key={g.label} scope="col">{g.label}</th>)}
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">All studies</th>
                {h.total.map((n, i) => <td key={h.groups[i].label}>{n}</td>)}
              </tr>
              {h.byClass.map((c) => (
                <tr key={c.cls}>
                  <th scope="row">{CLASS_LABELS[c.cls]}</th>
                  {c.counts.map((n, i) => (
                    <td key={h.groups[i].label}>
                      {n ? <Link to={listHref({ classes: [c.cls], years: h.groups[i].years })}>{n}</Link> : 0}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** One row of bars. The row is one tab stop; arrow keys move between its bars. */
function HistoryRow({ label, cls, counts, max, groups, href, onHover, total = false }: {
  label: string;
  cls?: DrugClass;
  counts: number[];
  max: number;
  groups: Group[];
  href: (i: number) => string;
  onHover: (text: string | null) => void;
  total?: boolean;
}) {
  const filled = counts.flatMap((n, i) => (n ? [i] : []));
  const [active, setActive] = useState(filled[0] ?? -1);
  const refs = useRef<(HTMLAnchorElement | null)[]>([]);
  const name = (i: number) => `${label}, ${groups[i].label}: ${plural(counts[i], "study", "studies")}`;
  const onKey = (e: KeyboardEvent, i: number) => {
    const at = filled.indexOf(i);
    const next = e.key === "ArrowRight" ? filled[at + 1] : e.key === "ArrowLeft" ? filled[at - 1]
      : e.key === "Home" ? filled[0] : e.key === "End" ? filled[filled.length - 1] : undefined;
    if (next === undefined) return;
    e.preventDefault();
    setActive(next);
    refs.current[next]?.focus();
  };
  return (
    <div className={`history-row${total ? " history-row-total" : ""}`} data-class={cls}>
      <span className="history-label">
        {cls ? <Link to={listHref({ classes: [cls] })}>{label}</Link> : label}
        <span className="history-max small">max {max}</span>
      </span>
      <span className="history-track">
        {counts.map((n, i) =>
          n ? (
            <Link
              key={groups[i].label}
              ref={(el) => { refs.current[i] = el; }}
              to={href(i)}
              className="history-bar"
              tabIndex={i === active ? 0 : -1}
              aria-label={name(i)}
              onKeyDown={(e) => onKey(e, i)}
              onMouseEnter={() => onHover(name(i))}
              onMouseLeave={() => onHover(null)}
              onFocus={() => { setActive(i); onHover(name(i)); }}
              onBlur={() => onHover(null)}
            >
              <span style={{ height: `${Math.max(8, (n / max) * 100)}%` }} />
            </Link>
          ) : (
            <span key={groups[i].label} className="history-gap" />
          ),
        )}
      </span>
    </div>
  );
}
