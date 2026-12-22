import type { ClassHistory, DrugClass } from "../../data/overview";

export type Group = { years: number[]; label: string };
export type BinnedHistory = { groups: Group[]; total: number[]; byClass: { cls: DrugClass; counts: number[]; max: number }[] };

/** Rows whose tallest bar is this many studies or fewer count as sparse. */
const SPARSE_MAX = 2;

/**
 * One bar per start year, or per two years when more than half the class rows have no bar taller than
 * {@link SPARSE_MAX} studies: then single years are mostly empty and the shape is lost.
 */
export function binYears(h: ClassHistory): BinnedHistory {
  const sparse = h.byClass.filter((c) => c.max <= SPARSE_MAX).length > h.byClass.length / 2;
  const size = sparse ? 2 : 1;
  const start = sparse && h.years.length ? h.years[0] - (h.years[0] % 2) : h.years[0];
  const groups: Group[] = [];
  for (let i = 0; h.years.length && start + i * size <= h.years[h.years.length - 1]; i++) {
    const years = Array.from({ length: size }, (_, k) => start + i * size + k);
    groups.push({ years, label: size === 1 ? String(years[0]) : `${years[0]}–${String(years[1]).slice(2)}` });
  }
  const sum = (counts: number[]) => groups.map((g) => g.years.reduce((s, y) => s + (counts[h.years.indexOf(y)] ?? 0), 0));
  const byClass = h.byClass.map((c) => {
    const counts = sum(c.counts);
    return { cls: c.cls, counts, max: Math.max(0, ...counts) };
  });
  return { groups, total: sum(h.total), byClass };
}
