import { useId, useState } from "react";
import { Link } from "react-router-dom";
import {
  CLASS_LABELS,
  classBreakdown,
  funnel,
  LINE_LABELS,
  listHref,
  STAGE_LABELS,
  widerCount,
  type Line,
  type OverviewFilters,
  type Stage,
} from "../../data/overview";
import type { IndexRow } from "../../data/types";
import { plural } from "../../lib/format";

type Selection = { stage: Stage; line?: Line };

/** Under this share of all studies a segment's label is left to its button name, the panel and the table. */
const LABEL_SHARE = 0.05;

const filtersOf = (s: Selection): OverviewFilters =>
  ({ stages: [s.stage], lines: s.line ? [s.line] : [], classes: [], years: [], wider: false });

function nameOf(s: Selection): string {
  return s.line ? `${STAGE_LABELS[s.stage]}, ${LINE_LABELS[s.line].toLowerCase()}` : STAGE_LABELS[s.stage];
}

/**
 * A segment's spoken name starts with what it shows ("52 First-line"), so voice control users can say what they see,
 * then names the stage a line segment sits in. The title and the table keep the full wording.
 */
function spokenName(s: Selection, count: number): string {
  const n = count.toLocaleString("en-US");
  return s.line ? `${n} ${LINE_LABELS[s.line]}, ${STAGE_LABELS[s.stage].toLowerCase()}` : `${n} ${STAGE_LABELS[s.stage]}`;
}

/** The note that the "wider" link adds: trials open to either stage, more than one line, or both. */
function widerText(s: Selection): string | null {
  const stage = s.stage === "limited" || s.stage === "extensive";
  const line = s.line === "first_line" || s.line === "maintenance" || s.line === "relapsed";
  if (stage && line) return "open to either stage or more than one line";
  if (stage) return "open to either stage";
  if (line) return "open to more than one line";
  return null;
}

/**
 * Nested bars: all small cell lung cancer studies, split by stage, each stage split by line of treatment.
 * Widths are proportional to counts; every segment is a button that opens a panel with its drug classes and
 * a link to exactly its studies.
 */
export function SettingChart({ rows }: { rows: IndexRow[] }) {
  const { total, bands } = funnel(rows);
  const [selected, setSelected] = useState<Selection | null>(null);
  const [table, setTable] = useState(false);
  const headingId = useId();
  const panelId = useId();
  const isOn = (s: Selection) => selected?.stage === s.stage && selected?.line === s.line;
  const select = (s: Selection) => setSelected(isOn(s) ? null : s);

  const segmentButton = (s: Selection, count: number, extraClass: string) => (
    <button
      type="button"
      className={`seg ${extraClass}${count / total < LABEL_SHARE ? " seg-narrow" : ""}`}
      style={{ flexGrow: count }}
      aria-pressed={isOn(s)}
      aria-controls={panelId}
      aria-label={spokenName(s, count)}
      title={`${nameOf(s)}: ${plural(count, "study", "studies")}`}
      onClick={() => select(s)}
    >
      <span className="seg-fill" aria-hidden="true" />
      <span className="seg-label" aria-hidden="true">
        <span className="seg-count">{count.toLocaleString("en-US")}</span> {s.line ? LINE_LABELS[s.line] : STAGE_LABELS[s.stage]}
      </span>
    </button>
  );

  const tableRows: { s: Selection; count: number }[] = bands.flatMap((b) =>
    b.count ? [{ s: { stage: b.stage }, count: b.count }, ...b.lines.filter((l) => l.count).map((l) => ({ s: { stage: b.stage, line: l.line }, count: l.count }))] : []);

  return (
    <section className="chart" aria-labelledby={headingId}>
      <h2 id={headingId}>Who the trials are for</h2>
      <p className="chart-question">
        <strong>Question:</strong> Which patients do these trials enroll: limited or extensive stage, first treatment
        or after a relapse?
      </p>
      <p className="chart-intro">
        Small cell lung cancer trials are organized by stage and by line of treatment. Each bar is split in proportion
        to the number of studies. Select a part to see what those trials test.
      </p>
      <div className="funnel" role="group" aria-label="Who the trials are for: stage, then line of treatment">
        <div className="funnel-axes" aria-hidden="true">
          <span>All</span>
          <span>Stage</span>
          <span>Line</span>
        </div>
        <div className="funnel-plot">
        <div className="funnel-total">{plural(total, "small cell lung cancer study", "small cell lung cancer studies")}</div>
        <div className="funnel-bands">
          {bands.filter((b) => b.count).map((b) => (
            <div key={b.stage} className={`band band-${b.stage}`} style={{ flexGrow: b.count }}>
              {segmentButton({ stage: b.stage }, b.count, "seg-stage")}
              <div className="band-lines">
                {b.lines.filter((l) => l.count).map((l) => (
                  <span key={l.line} className="band-line" style={{ flexGrow: l.count }}>
                    {segmentButton({ stage: b.stage, line: l.line }, l.count, `seg-line seg-${l.line}`)}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
        </div>
      </div>
      <ul className="legend" aria-label="Line of treatment colours">
        {(["first_line", "maintenance", "relapsed", "more_than_one", "not_stated"] as Line[]).map((l) => (
          <li key={l}><span className={`swatch seg-${l}`} aria-hidden="true" /> {LINE_LABELS[l]}</li>
        ))}
      </ul>

      <SelectionPanel id={panelId} rows={rows} selected={selected} total={total} />

      <button type="button" className="table-toggle" aria-expanded={table} onClick={() => setTable(!table)}>
        {table ? "Hide table" : "Show as table"}
      </button>
      {table && (
        <table className="chart-table">
          <caption>Who the trials are for, by stage and line of treatment</caption>
          <thead>
            <tr><th scope="col">Stage and line</th><th scope="col">Studies</th></tr>
          </thead>
          <tbody>
            {tableRows.map(({ s, count }) => (
              <tr key={`${s.stage}-${s.line ?? ""}`} className={s.line ? "row-line" : "row-stage"}>
                <th scope="row">{nameOf(s)}</th>
                <td>
                  <Link to={listHref(filtersOf(s))} aria-label={`${nameOf(s)}: ${plural(count, "study", "studies")}`}>
                    {count.toLocaleString("en-US")}
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function SelectionPanel({ id, rows, selected, total }: { id: string; rows: IndexRow[]; selected: Selection | null; total: number }) {
  const headingId = useId();
  if (!selected) {
    return (
      <div id={id} className="chart-panel chart-panel-empty" aria-live="polite">
        <p>Select a stage or line of treatment to see what its trials test. {plural(total, "study", "studies")} in all.</p>
      </div>
    );
  }
  const f = filtersOf(selected);
  const breakdown = classBreakdown(rows, f).filter((c) => c.count > 0);
  const count = rows.filter((r) => r.in_universe && r.stage === selected.stage && (!selected.line || r.line === selected.line)).length;
  const max = Math.max(1, ...breakdown.map((c) => c.count));
  const more = widerCount(rows, f) - count;
  const wider = widerText(selected);
  return (
    <section id={id} className="chart-panel" aria-labelledby={headingId} aria-live="polite">
      <h3 id={headingId}>{nameOf(selected)}: {plural(count, "study", "studies")}</h3>
      <p className="small">What these trials test (a trial can test more than one kind):</p>
      <ul className="class-bars">
        {breakdown.map((c) => (
          <li key={c.cls}>
            <span className="class-bar-label">{CLASS_LABELS[c.cls]}</span>
            <span className="class-bar" aria-hidden="true"><span style={{ width: `${(c.count / max) * 100}%` }} /></span>
            <span className="class-bar-count">{c.count.toLocaleString("en-US")}</span>
          </li>
        ))}
      </ul>
      <p className="panel-links">
        <Link to={listHref(f)}>Show these {plural(count, "study", "studies")}</Link>
        {wider && more > 0 && (
          <Link to={listHref({ ...f, wider: true })}>Include the {more.toLocaleString("en-US")} {wider}</Link>
        )}
      </p>
    </section>
  );
}
