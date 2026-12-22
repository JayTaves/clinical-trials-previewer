import { PHASE_CHOICES } from "../data/phases";
import { plural } from "../lib/format";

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
        {PHASE_CHOICES.map(({ choice: c, short, name }) => {
          const on = c === "any" ? selected.length === 0 : selected.includes(c);
          const count = counts[c] ?? 0;
          return (
            <button
              key={c}
              type="button"
              aria-pressed={on}
              aria-label={`${name}, ${plural(count, "study", "studies")}`}
              className={`phase-choice${c === "any" || c === "none" ? " wide" : ""}`}
              onClick={() => (c === "any" ? onClear() : onToggle(c))}
            >
              <span className="phase-choice-square" aria-hidden="true">{short}</span>
              <span className="phase-choice-count" aria-hidden="true">{count}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
