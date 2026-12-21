import { useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { Related } from "../data/types";

const GROUPS: { key: Related["direction"]; label: string; help: string }[] = [
  { key: "earlier_stage", label: "Earlier stage", help: "an earlier phase, or the same phase and less far through recruitment" },
  { key: "further_along", label: "Further along", help: "a later phase, or the same phase and further through recruitment" },
  { key: "other", label: "Other", help: "can't be ordered against this study" },
];

/** A trigger that reveals related studies, grouped by where they sit relative to this one. */
export function RelatedPopover({ label, title, links }: { label: string; title: string; links: Related[] }) {
  const [open, setOpen] = useState(false);
  const panelId = useId();
  const root = useRef<HTMLSpanElement>(null);
  return (
    <span
      className="popover-root"
      ref={root}
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onBlur={(e) => {
        if (!root.current?.contains(e.relatedTarget as Node | null)) setOpen(false);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") setOpen(false);
      }}
    >
      <button
        type="button"
        className="chip chip-link"
        aria-expanded={open}
        aria-controls={panelId}
        onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)} // focus and hover already open it; a toggle here would close it again
      >
        {label} <span className="chip-count">{links.length}</span>
      </button>
      <span id={panelId} role="region" aria-label={title} className="popover" hidden={!open}>
        <span className="popover-title">{title}</span>
        {GROUPS.map((g) => {
          const items = links.filter((l) => l.direction === g.key);
          if (!items.length) return null;
          return (
            <span key={g.key} className="popover-group">
              <span className="popover-heading" title={g.help}>
                {g.label}
              </span>
              <ul>
                {items.map((l) => (
                  <li key={`${l.relation}-${l.nct_id}`}>
                    <Link to={`/study/${l.nct_id}`}>{l.title}</Link>
                    <span className="muted small">
                      {" "}
                      {l.phase_label} · {l.status_label}
                    </span>
                  </li>
                ))}
              </ul>
            </span>
          );
        })}
      </span>
    </span>
  );
}
