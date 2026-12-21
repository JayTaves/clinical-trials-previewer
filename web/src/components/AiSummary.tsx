import { useState } from "react";
import type { AiSummary as AiSummaryData } from "../data/types";
import { formatTimestamp } from "../lib/format";
import { AiLabel } from "./AiLabel";

/** The AI's one-question summary, with one button that swaps in the registry's own brief summary. */
export function AiSummary({ summary, registrySummary }: { summary: AiSummaryData | null | undefined; registrySummary: string | null }) {
  const [original, setOriginal] = useState(false);
  if (!summary && !registrySummary) return null;
  if (!summary) {
    return (
      <section className="ai-summary" aria-label="Summary">
        <p className="muted ai-none small">AI summary not available for this study.</p>
        <div className="prose">{registrySummary}</div>
      </section>
    );
  }
  const p = summary.provenance;
  const description = [
    `Written by ${p.model} on ${formatTimestamp(p.generated_at)}.`,
    summary.judge_faithful !== null ? `Faithfulness to the record: ${summary.judge_faithful} of 5.` : null,
    summary.status === "passed" ? null : "Flagged for human review.",
  ].filter(Boolean).join(" ");
  return (
    <section className="ai-summary" aria-label="Summary">
      <div className="summary-head">
        {!original && <AiLabel to="/data-processing?section=ai-summaries" description={description} />}
        {registrySummary && (
          <button type="button" className="link-button small" aria-pressed={original} onClick={() => setOriginal((o) => !o)}>
            {original ? "View AI summary" : "View original"}
          </button>
        )}
      </div>
      {original ? <div className="prose">{registrySummary}</div> : <p className="ai-summary-text">{summary.text}</p>}
    </section>
  );
}
