import type { Study } from "../data/types";
import { dateTime, formatDate } from "../lib/format";

const STOPPED = new Set(["TERMINATED", "WITHDRAWN", "SUSPENDED"]);
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

interface Point {
  key: string;
  label: string;
  date: NonNullable<Study["dates"]["start"]>;
  time: number;
}

/**
 * Key dates top to bottom with the text beside each, and a Today marker in date order. A month-precision date
 * counts as the 1st of its month; a date on today itself sorts before the marker.
 */
export function StatusTimeline({ study, today = new Date() }: { study: Study; today?: Date }) {
  const { start, primary_completion, completion } = study.dates;
  const now = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  const stopped = STOPPED.has(study.status.overall);
  const points: Point[] = [];
  if (start) points.push({ key: "start", label: dateTime(start) > now ? "Starts" : "Started", date: start, time: dateTime(start) });
  if (primary_completion)
    points.push({ key: "primary", label: "Primary completion", date: primary_completion, time: dateTime(primary_completion) });
  if (completion)
    points.push({ key: "end", label: stopped ? study.status.label : "Study completion", date: completion, time: dateTime(completion) });

  if (!points.length) return <p className="muted">No dates are registered for this study.</p>;

  const past = points.filter((p) => p.time <= now);
  const future = points.filter((p) => p.time > now);
  const todayText = `${today.getUTCDate()} ${MONTHS[today.getUTCMonth()]} ${today.getUTCFullYear()}`;
  const item = (p: Point) => (
    <li
      key={p.key}
      className={`vt-point ${p.date.type === "ESTIMATED" ? "estimated" : "actual"} ${p.key === "end" && stopped ? "stopped" : ""}`}
    >
      <span className="vt-label">{p.label}</span>{" "}
      <span className="vt-date">
        {formatDate(p.date)}
        {p.date.type === "ESTIMATED" && <span className="estimated-note"> (estimated)</span>}
      </span>
    </li>
  );

  return (
    <div className="timeline">
      <ol className="vtimeline">
        {past.map(item)}
        <li className="timeline-today" aria-label={`Today, ${todayText}`}>
          <span className="vt-label">Today</span> <span className="vt-date">{todayText}</span>
        </li>
        {future.map(item)}
      </ol>
      {stopped && (
        <p className="stopped-note small">
          <strong>{study.status.label}.</strong>{" "}
          {study.status.why_stopped ? <>Reason given: “{study.status.why_stopped}”</> : "No reason given."}
        </p>
      )}
    </div>
  );
}
