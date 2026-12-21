export interface FilterOption {
  value: string;
  label: string;
  count: number;
}

export function FilterChips({
  legend,
  options,
  selected,
  onToggle,
}: {
  legend: string;
  options: FilterOption[];
  selected: string[];
  onToggle: (value: string) => void;
}) {
  return (
    <fieldset className="filter">
      <legend>{legend}</legend>
      <div className="chips">
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            className="chip chip-toggle"
            aria-pressed={selected.includes(o.value)}
            onClick={() => onToggle(o.value)}
          >
            {o.label} <span className="chip-count">{o.count}</span>
          </button>
        ))}
      </div>
    </fieldset>
  );
}
