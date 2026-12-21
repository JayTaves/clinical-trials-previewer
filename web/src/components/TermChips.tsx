import type { Related, Term } from "../data/types";
import { RelatedPopover } from "./RelatedPopover";

/** Conditions, interventions and tags; a chip with related studies opens them. */
export function TermChips({ terms, related }: { terms: Term[]; related: Related[] }) {
  if (!terms.length) return <p className="muted">No MeSH terms or tags beyond small cell lung cancer itself.</p>;
  return (
    <ul className="chips">
      {terms.map((t) => {
        const links = related.filter((r) => r.relation === "shared_term" && r.term === t.key);
        return (
          <li key={t.key}>
            {links.length ? (
              <RelatedPopover label={t.label} title={`Other studies involving ${t.label}`} links={links} />
            ) : (
              <span className={`chip chip-${t.kind}`}>{t.label}</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}
