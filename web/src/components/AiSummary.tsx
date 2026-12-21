import { useState } from "react";
import { Link } from "react-router-dom";
import type { AiSummary as AiSummaryData } from "../data/types";
import { formatTimestamp } from "../lib/format";
import { AiLabel } from "./AiLabel";
import { HelpTip } from "./HelpTip";

/** The AI's one-question summary, with a switch to the registry's own brief summary. */
export function AiSummary({ summary, registrySummary }: { summary: AiSummaryData | null | undefined; registrySummary: string | null }) {
  const [view, setView] = useState<"ai" | "registry">(summary ? "ai" : "registry");
  if (!summary) {
    return (
      <section className="ai-summary summary-card" aria-label="Summary">
        <p className="muted ai-none small">AI summary not available for this study.</p>
        {registrySummary && <div className="prose">{registrySummary}</div>}
      </section>
    );
  }
  const p = summary.provenance;
  return (
    <section className="ai-summary summary-card" aria-label="Summary">
      <div className="summary-head">
        {registrySummary && (
          <div className="switch" role="group" aria-label="Which summary">
            <button type="button" aria-pressed={view === "ai"} onClick={() => setView("ai")}>
              AI summary
            </button>
            <button type="button" aria-pressed={view === "registry"} onClick={() => setView("registry")}>
              Registry summary
            </button>
          </div>
        )}
        {view === "ai" && <AiLabel />}
        {view === "ai" && (
          <HelpTip label="this AI summary">
            <dl className="kv">
              <dt>Model</dt>
              <dd>{p.model}</dd>
              <dt>Generated</dt>
              <dd>{formatTimestamp(p.generated_at)}</dd>
              <dt>Checks</dt>
              <dd>{summary.status === "passed" ? "Passed" : "Passed, flagged for human review"}</dd>
              {summary.judge_faithful !== null && (
                <>
                  <dt>Faithfulness</dt>
                  <dd>
                    {summary.judge_faithful} of 5{summary.judge_notes ? `: ${summary.judge_notes}` : ""}
                  </dd>
                </>
              )}
            </dl>
          </HelpTip>
        )}
      </div>
      {view === "ai" ? (
        <>
          <p className="ai-summary-text">{summary.text}</p>
          <p className="small">
            <Link to="/data-processing?section=ai-summaries">How AI summaries are made</Link>
          </p>
        </>
      ) : (
        <div className="prose">{registrySummary}</div>
      )}
    </section>
  );
}
