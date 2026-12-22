import { PHASES } from "../data/phases";
import type { PhaseInfo } from "../data/types";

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
  const width = PHASES.length * size + (PHASES.length - 1) * gap;
  return (
    <figure className="phase-track">
      <svg viewBox={`0 0 ${width} ${size}`} role="img" aria-label={`${phase.label} of 4`} className="phase-svg">
        {PHASES.map((step, i) => {
          const on = active.has(step.code);
          const x = i * (size + gap);
          return (
            <g key={step.code} data-step={step.code} data-filled={on ? "true" : "false"} className={on ? "step on" : "step"}>
              <rect className="phase-square" x={x + 1} y={1} width={size - 2} height={size - 2} rx={4} />
              <text x={x + size / 2} y={size / 2 + 5} textAnchor="middle" className="phase-square-text">
                {step.short}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
