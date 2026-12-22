import { useEffect, useId, useRef, useState, type ReactNode } from "react";

/** Closes the help tip that is open, if any: only one is open at a time. */
let closeOpenTip: (() => void) | null = null;

/** A "?" button that toggles a short explanation. Escape, a click outside or moving focus away closes it. */
export function HelpTip({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    closeOpenTip?.();
    const close = () => setOpen(false);
    closeOpenTip = close;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    const onPointer = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onPointer);
    return () => {
      if (closeOpenTip === close) closeOpenTip = null;
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onPointer);
    };
  }, [open]);

  return (
    <div
      className="helptip"
      ref={root}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <button
        ref={button}
        type="button"
        className="helptip-button"
        aria-label={`About ${label}`}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
      >
        ?
      </button>
      {open && (
        // Focusable, so a click inside it keeps focus in the tip and doesn't close it.
        <div id={id} className="helptip-pop small" tabIndex={-1}>
          {children}
        </div>
      )}
    </div>
  );
}
