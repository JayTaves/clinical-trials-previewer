import type { PhaseInfo } from "../data/types";

export const PHASE_STEPS = [
  { key: "EARLY_PHASE1", short: "Early 1", help: "A very small first look in people, often at low doses." },
  { key: "PHASE1", short: "1", help: "First tests in a small group: is it safe, and what dose should be used?" },
  { key: "PHASE2", short: "2", help: "Does it work well enough to keep testing, and what are the side effects?" },
  { key: "PHASE3", short: "3", help: "A large comparison with standard treatment; approval usually rests on these." },
  { key: "PHASE4", short: "4", help: "After approval: long-term safety and use in everyday care." },
];

const NO_PHASE: Record<string, string> = {
  "Not phased":
    "Phases describe the testing of drugs and biologics. This study (for example a device, radiation, diagnostic or behavioral study) isn't divided into phases.",
  Observational: "Observational studies follow people without assigning a treatment, so they have no phase.",
  "Expanded access": "Expanded access provides a treatment outside a clinical trial, so it has no phase.",
  "Phase not reported": "The registry record doesn't give a phase for this study.",
};

export function PhaseTrack({ phase }: { phase: PhaseInfo }) {
  if (phase.rank === null) {
    return (
      <div className="phase-none">
        <p className="phase-none-label">{phase.label}</p>
        <p className="muted small">{NO_PHASE[phase.label] ?? ""}</p>
      </div>
    );
  }
  const active = new Set<string>(phase.phases);
  const size = 40;
  const gap = 8;
  const width = PHASE_STEPS.length * size + (PHASE_STEPS.length - 1) * gap;
  return (
    <figure className="phase-track">
      <svg viewBox={`0 0 ${width} ${size + 18}`} role="img" aria-label={`${phase.label} of 4`} className="phase-svg">
        {PHASE_STEPS.map((step, i) => {
          const on = active.has(step.key);
          const x = i * (size + gap);
          return (
            <g key={step.key} data-step={step.key} data-filled={on ? "true" : "false"} className={on ? "step on" : "step"}>
              <rect className="phase-square" x={x + 1} y={1} width={size - 2} height={size - 2} rx={4} />
              <text x={x + size / 2} y={size / 2 + 5} textAnchor="middle" className="phase-square-text">
                {step.short === "Early 1" ? "E1" : step.short}
              </text>
            </g>
          );
        })}
      </svg>
      <figcaption className="small">
        {phase.label}
        {active.has("EARLY_PHASE1") ? " (E1 = Early Phase 1)" : ""}
      </figcaption>
    </figure>
  );
}
