import { useId, useMemo, useState, type KeyboardEvent } from "react";
import { KIND_LABEL, parseLimit, suggest, type Suggestion } from "../data/search";
import { plural } from "../lib/format";
import { HelpTip } from "./HelpTip";

/**
 * The study list's search: free text filters as you type, and a list suggests structured filters (requirements,
 * limits, topics, drugs, sponsors, phases, statuses). Picking one, or pressing Enter on a typed limit such as
 * "ecog <= 1", hands it to `onPick`.
 */
export function SearchBox({ value, onChange, vocab, onPick }: {
  value: string;
  onChange: (v: string) => void;
  vocab: Suggestion[];
  onPick: (s: Suggestion) => void;
}) {
  const id = useId();
  const listId = `${id}-list`;
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const options = useMemo(() => suggest(vocab, value), [vocab, value]);
  const expanded = open && options.length > 0;

  const pick = (s: Suggestion) => {
    onPick(s);
    setOpen(false);
    setActive(-1);
  };
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!options.length) return;
      e.preventDefault();
      setOpen(true);
      const last = options.length - 1;
      setActive((a) => (e.key === "ArrowDown" ? (a >= last ? 0 : a + 1) : a <= 0 ? last : a - 1));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const chosen = expanded && active >= 0 ? options[active] : parseLimit(value, vocab);
      if (chosen) pick(chosen);
    } else if (e.key === "Escape" && expanded) {
      e.preventDefault();
      setOpen(false);
      setActive(-1);
    }
  };

  return (
    <div className="search">
      <div className="search-head">
        <label htmlFor={id}>Search studies, requirements, topics and drugs</label>
        <HelpTip label="search">
          <p>Typing filters studies by their title, summary, sponsor, ID, topics, drugs and eligibility requirements.</p>
          <p>
            The list suggests filters to add, such as an eligibility requirement or a limit like “Performance status ≤ 1”.
            You can also type a limit, such as <kbd>ecog &lt;= 1</kbd> or <kbd>anc &gt;= 1.5</kbd>, and press Enter.
          </p>
          <p>
            A limit matches studies that state exactly that limit: “≤ 1” doesn’t include studies that allow up to 2. Limits
            come from the AI-extracted eligibility, so only AI-processed studies have them.
          </p>
        </HelpTip>
      </div>
      <input
        id={id}
        type="text"
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-activedescendant={expanded && active >= 0 ? `${id}-opt-${active}` : undefined}
        value={value}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
          setActive(-1);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {expanded && (
        <ul className="suggestions" role="listbox" id={listId} aria-label="Suggested filters">
          {options.map((s, i) => (
            <li
              key={`${s.param}-${s.value}`}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "suggestion active" : "suggestion"}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(s)}
            >
              <span className="suggestion-label">{s.label}</span>
              <span className="suggestion-meta small">
                {" · "}
                {KIND_LABEL[s.kind]} · {plural(s.count, "study", "studies")}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
