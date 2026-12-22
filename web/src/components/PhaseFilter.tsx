import { PHASE_CHOICES } from "../data/phases";
import { plural } from "../lib/format";

/**
 * A square's spoken name starts with what it shows ("E1", then the count), so someone using voice control can say
 * what they see; the full phase name follows when it adds something.
 */
function spokenName(short: string, name: string, count: number): string {
  const base = `${short}, ${plural(count, "study", "studies")}`;
  return name === short ? base : `${base} (${short === "Any" ? name.toLowerCase() : name})`;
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
        {PHASE_CHOICES.map(({ choice: c, short, name }) => {
          const on = c === "any" ? selected.length === 0 : selected.includes(c);
          const count = counts[c] ?? 0;
          return (
            <button
              key={c}
              type="button"
              aria-pressed={on}
              aria-label={spokenName(short, name, count)}
              className="phase-choice"
              onClick={() => (c === "any" ? onClear() : onToggle(c))}
            >
              <span className="phase-choice-square" aria-hidden="true">{short}</span>
              {" " /* so the visible text reads "E1 10", not "E110" */}
              <span className="phase-choice-count" aria-hidden="true">{count.toLocaleString("en-US")}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
