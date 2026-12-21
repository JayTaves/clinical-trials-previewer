import { useRef, type KeyboardEvent } from "react";
import type { IndexRow } from "../data/types";
import { plural } from "../lib/format";

/** The study list's phase choices, in the order the squares show them; the URL holds one as `?phase=`. */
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

/** Phase squares as a single-choice radio group; arrow keys move between squares and select. */
export function PhaseFilter({ counts, value, onChange }: {
  counts: Record<string, number>;
  value: string;
  onChange: (v: string) => void;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const current = Math.max(0, PHASE_CHOICES.indexOf(value as (typeof PHASE_CHOICES)[number]));
  const move = (e: KeyboardEvent, i: number) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    const to = e.key === "Home" ? 0 : e.key === "End" ? PHASE_CHOICES.length - 1 : step ? (i + step + PHASE_CHOICES.length) % PHASE_CHOICES.length : -1;
    if (to < 0) return;
    e.preventDefault();
    refs.current[to]?.focus();
    onChange(PHASE_CHOICES[to]);
  };
  return (
    <div className="filter">
      <span className="filter-legend" id="phase-filter-label">Phase</span>
      <div className="phase-filter" role="radiogroup" aria-labelledby="phase-filter-label">
        {PHASE_CHOICES.map((c, i) => {
          const checked = i === current;
          const count = counts[c] ?? 0;
          return (
            <button
              key={c}
              ref={(el) => {
                refs.current[i] = el;
              }}
              type="button"
              role="radio"
              aria-checked={checked}
              aria-label={`${NAME[c] ?? `Phase ${c}`}, ${plural(count, "study", "studies")}`}
              tabIndex={checked ? 0 : -1}
              className={`phase-choice${c === "any" || c === "none" ? " wide" : ""}`}
              onClick={() => onChange(c)}
              onKeyDown={(e) => move(e, i)}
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
