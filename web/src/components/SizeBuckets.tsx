import type { ReactNode } from "react";
import type { Enrollment, EnrollmentBucket } from "../data/types";
import { HelpTip } from "./HelpTip";
import { Meeple } from "./Meeple";

const range = (b: EnrollmentBucket) => (b.max === null ? `${b.min}+` : `${b.min}–${b.max}`);

/**
 * The sidebar's Size box: the participant count as the heading, then one line per size group, its pawns and range;
 * the study's row is highlighted.
 */
export function SizeBuckets({ enrollment, bucket, buckets, help }: {
  enrollment: Enrollment;
  bucket: string | null;
  buckets: EnrollmentBucket[];
  help: ReactNode;
}) {
  const kind = enrollment.type === "ESTIMATED" ? "Estimated" : enrollment.type === "ACTUAL" ? "Actual" : null;
  const heading = enrollment.count === null ? "Size not stated" : `${enrollment.count.toLocaleString("en-US")} participants`;
  return (
    <section className="sidebar-item" aria-label="Size">
      <div className="sidebar-head">
        <h3>{heading}</h3>
        {kind && <span className="size-kind small muted">{kind}</span>}
        <HelpTip label="study size">{help}</HelpTip>
      </div>
      {buckets.length > 0 && (
        <ol className="size-buckets">
          {buckets.map((b, i) => {
            const here = b.label === bucket;
            return (
              <li key={b.label} className={here ? "size-bucket here" : "size-bucket"} aria-current={here ? "true" : undefined}>
                <span className="meeples">
                  {Array.from({ length: i + 1 }, (_, j) => (
                    <Meeple key={j} filled={here} />
                  ))}
                </span>
                <span className="size-range small">{range(b)}</span>
                <span className="visually-hidden">{b.label}{here ? ", this study" : ""}</span>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
