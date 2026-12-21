import type { Enrollment } from "../data/types";

export function SizeBadge({ enrollment, bucket }: { enrollment: Enrollment; bucket: string | null }) {
  if (enrollment.count === null) return <p className="muted">The registry gives no participant count.</p>;
  const kind = enrollment.type === "ESTIMATED" ? "Estimated" : enrollment.type === "ACTUAL" ? "Actual" : null;
  return (
    <div className="size">
      <p className="size-count">
        {enrollment.count.toLocaleString("en-US")} participants
        {kind && <span className="size-kind"> · {kind}</span>}
      </p>
      {bucket && (
        <p className="small">
          <span className="badge">{bucket}</span> compared with all small cell lung cancer studies
        </p>
      )}
      {kind === "Estimated" && <p className="muted small">An estimated count is the sponsor's target, not who has joined.</p>}
    </div>
  );
}
