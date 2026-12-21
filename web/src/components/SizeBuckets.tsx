import type { Enrollment, EnrollmentBucket } from "../data/types";
import { Meeple } from "./Meeple";

/** The four size groups side by side, bucket i with i + 1 pawns; the study's own group is highlighted. */
export function SizeBuckets({ enrollment, bucket, buckets }: { enrollment: Enrollment; bucket: string | null; buckets: EnrollmentBucket[] }) {
  const kind = enrollment.type === "ESTIMATED" ? "Estimated" : enrollment.type === "ACTUAL" ? "Actual" : null;
  return (
    <div className="size">
      {enrollment.count === null ? (
        <p className="size-count muted">Size not stated</p>
      ) : (
        <p className="size-count">
          {enrollment.count.toLocaleString("en-US")} participants
          {kind && <span className="size-kind"> · {kind}</span>}
        </p>
      )}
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
                <span className="size-bucket-label">{b.label}</span>
                {here && <span className="size-here">This study</span>}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
