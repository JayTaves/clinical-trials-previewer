import type { IndexRow } from "../data/types";
import { plural } from "../lib/format";

/** The study list's phase choices, in the order the squares show them; the URL holds the selected ones as repeated `?phase=`. */
export const PHASE_CHOICES = ["any", "early1", "1", "2", "3", "4", "none"] as const;

const CODE: Record<string, string> = { early1: "EARLY_PHASE1", "1": "PHASE1", "2": "PHASE2", "3": "PHASE3", "4": "PHASE4" };
const SHORT: Record<string, string> = { any: "Any", early1: "E1", none: "No phase" };
const NAME: Record<string, string> = { any: "Any phase", early1: "Early Phase 1", none: "No phase" };

/** Whether a study belongs under a phase square: a Phase 1/2 study is under both 1 and 2. */
export function phaseMatches(row: IndexRow, choice: string): boolean {
  if (choice === "any") return true;
  if (choice === "none") return row.phases.length === 0;
  return row.phases.includes(CODE[choice] ?? "");
}

/**
 * Phase squares as toggles: any combination can be on, and clicking a lit square turns it off. "Any" clears them
 * and is lit when none is on.
 */
export function PhaseFilter({ counts, selected, onToggle, onClear }: {
  counts: Record<string, number>;
  selected: string[];
  onToggle: (v: string) => void;
  onClear: () => void;
}) {
  return (
    <div className="filter">
      <span className="filter-legend" id="phase-filter-label">Phase</span>
      <div className="phase-filter" role="group" aria-labelledby="phase-filter-label">
        {PHASE_CHOICES.map((c) => {
          const on = c === "any" ? selected.length === 0 : selected.includes(c);
          const count = counts[c] ?? 0;
          return (
            <button
              key={c}
              type="button"
              aria-pressed={on}
              aria-label={`${NAME[c] ?? `Phase ${c}`}, ${plural(count, "study", "studies")}`}
              className={`phase-choice${c === "any" || c === "none" ? " wide" : ""}`}
              onClick={() => (c === "any" ? onClear() : onToggle(c))}
            >
              <span className="phase-choice-square" aria-hidden="true">{SHORT[c] ?? c}</span>
              <span className="phase-choice-count" aria-hidden="true">{count}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
