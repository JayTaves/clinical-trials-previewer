import type { IndexRow } from "./types";

/** The registry's phases in order: the study page's squares and their help, and the study list's phase filter. */
export const PHASES = [
  { choice: "early1", code: "EARLY_PHASE1", short: "E1", name: "Early Phase 1", help: "A very small first look in people, often at low doses." },
  { choice: "1", code: "PHASE1", short: "1", name: "Phase 1", help: "First tests in a small group: is it safe, and what dose should be used?" },
  { choice: "2", code: "PHASE2", short: "2", name: "Phase 2", help: "Does it work well enough to keep testing, and what are the side effects?" },
  { choice: "3", code: "PHASE3", short: "3", name: "Phase 3", help: "A large comparison with standard treatment; approval usually rests on these." },
  { choice: "4", code: "PHASE4", short: "4", name: "Phase 4", help: "After approval: long-term safety and use in everyday care." },
];

/** The study list's phase squares, in order; the URL holds the selected choices as repeated `?phase=`. */
export const PHASE_CHOICES: { choice: string; short: string; name: string }[] = [
  { choice: "any", short: "Any", name: "Any phase" },
  ...PHASES,
  { choice: "none", short: "No phase", name: "No phase" },
];

/** Whether a study belongs under a phase choice: a Phase 1/2 study is under both 1 and 2. */
export function phaseMatches(row: Pick<IndexRow, "phases">, choice: string): boolean {
  if (choice === "any") return true;
  if (choice === "none") return row.phases.length === 0;
  return row.phases.includes(PHASES.find((p) => p.choice === choice)?.code ?? "");
}
