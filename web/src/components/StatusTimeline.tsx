import type { Study } from "../data/types";
import { dateTime, formatDate } from "../lib/format";

const STOPPED = new Set(["TERMINATED", "WITHDRAWN", "SUSPENDED"]);

interface Point {
  key: string;
  label: string;
  date: NonNullable<Study["dates"]["start"]>;
}

export function StatusTimeline({ study, today = new Date() }: { study: Study; today?: Date }) {
  const { start, primary_completion, completion } = study.dates;
  const now = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  const stopped = STOPPED.has(study.status.overall);
  const points: Point[] = [];
  if (start) points.push({ key: "start", label: dateTime(start) > now ? "Starts" : "Started", date: start });
  if (primary_completion)
    points.push({ key: "primary", label: "Main results expected", date: primary_completion });
  if (completion) points.push({ key: "end", label: stopped ? "Stopped" : "Study ends", date: completion });

  if (!points.length) return <p className="muted">No dates are registered for this study.</p>;

  const times = [...points.map((p) => dateTime(p.date)), now];
  const min = Math.min(...times);
  const max = Math.max(...times);
  const width = 300;
  const x = (t: number) => (max === min ? width / 2 : 12 + ((t - min) / (max - min)) * (width - 24));

  return (
    <figure className="timeline">
      <svg viewBox={`0 0 ${width} 40`} aria-hidden="true" className="timeline-svg">
        {points.slice(1).map((p, i) => (
          <line
            key={p.key}
            x1={x(dateTime(points[i].date))}
            x2={x(dateTime(p.date))}
            y1={20}
            y2={20}
            className={p.date.type === "ESTIMATED" ? "segment estimated" : "segment"}
            data-testid={`segment-${p.key}`}
          />
        ))}
        {points.map((p) => (
          <circle
            key={p.key}
            cx={x(dateTime(p.date))}
            cy={20}
            r={6}
            className={`marker ${p.key === "end" && stopped ? "stopped" : ""} ${p.date.type === "ESTIMATED" ? "estimated" : ""}`}
          />
        ))}
        <line x1={x(now)} x2={x(now)} y1={6} y2={34} className="today" />
      </svg>
      <figcaption>
        <dl className="timeline-list">
          {points.map((p) => (
            <div key={p.key}>
              <dt>{p.label}</dt>
              <dd>
                {formatDate(p.date)}
                {p.date.type === "ESTIMATED" && <span className="estimated-note"> (estimated)</span>}
              </dd>
            </div>
          ))}
        </dl>
        <p className="muted small">The vertical line marks today. Dashed parts are estimated dates.</p>
        {stopped && (
          <p className="stopped-note">
            <strong>{study.status.label}.</strong>{" "}
            {study.status.why_stopped ? <>Reason given: “{study.status.why_stopped}”</> : "No reason given."}
          </p>
        )}
      </figcaption>
    </figure>
  );
}
