import { useState } from "react";
import type { Study } from "../data/types";
import { formatDate, startOfDate } from "../lib/format";

const STOPPED = new Set(["TERMINATED", "WITHDRAWN", "SUSPENDED"]);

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
export function StatusTimeline({ study, today: fixedToday }: { study: Study; today?: Date }) {
  // The reader's own calendar day (not UTC's, which is already tomorrow on a US evening), read once.
  const [now] = useState(() => {
    const t = fixedToday ?? new Date();
    return Date.UTC(t.getFullYear(), t.getMonth(), t.getDate());
  });
  const { start, primary_completion, completion } = study.dates;
  const stopped = STOPPED.has(study.status.overall);
  const points: Point[] = [];
  if (start) {
    const time = startOfDate(start);
    points.push({ key: "start", label: time > now ? "Starts" : "Started", date: start, time });
  }
  if (primary_completion)
    points.push({ key: "primary", label: "Primary completion", date: primary_completion, time: startOfDate(primary_completion) });
  if (completion)
    points.push({ key: "end", label: stopped ? study.status.label : "Study completion", date: completion, time: startOfDate(completion) });

  if (!points.length) return <p className="muted">No dates are registered for this study.</p>;

  const past = points.filter((p) => p.time <= now);
  const future = points.filter((p) => p.time > now);
  const todayText = formatDate({ value: new Date(now).toISOString().slice(0, 10), precision: "day" });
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
          <span className="vt-label">Today</span>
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
