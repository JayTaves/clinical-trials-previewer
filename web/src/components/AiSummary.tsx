import type { AiSummary as AiSummaryData } from "../data/types";
import { formatTimestamp } from "../lib/format";

export function AiSummary({ summary }: { summary: AiSummaryData | null | undefined }) {
  if (!summary) return <p className="muted ai-none">AI summary not available for this study.</p>;
  const p = summary.provenance;
  return (
    <section className="ai-summary" aria-label="AI-generated summary">
      <span className="badge badge-ai">AI-generated</span>
      <p className="ai-summary-text">{summary.text}</p>
      <details>
        <summary>How this summary was made</summary>
        <p className="small">
          Written by {p.model} from the registry's title, summary and description, then checked automatically for
          length, overclaiming and unexplained jargon, and scored for faithfulness by a second model call. It can still
          be wrong: the official record is the source of truth.
        </p>
        <dl className="small kv">
          <dt>Model</dt>
          <dd>{p.model}</dd>
          <dt>Prompt version</dt>
          <dd>{p.prompt_version}</dd>
          <dt>Generated</dt>
          <dd>{formatTimestamp(p.generated_at)}</dd>
          <dt>Automatic checks</dt>
          <dd>{summary.status === "passed" ? "Passed" : "Passed, flagged for human review"}</dd>
          {summary.judge_faithful !== null && (
            <>
              <dt>Faithfulness score</dt>
              <dd>
                {summary.judge_faithful} of 5{summary.judge_notes ? `: ${summary.judge_notes}` : ""}
              </dd>
            </>
          )}
        </dl>
      </details>
    </section>
  );
}
