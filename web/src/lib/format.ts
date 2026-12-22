import type { FlexDate } from "../data/types";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** A registry date at the precision it was registered: "2024", "Mar 2024" or "Mar 5, 2024". */
export function formatDate(date: Pick<FlexDate, "value" | "precision">): string {
  const [y, m, d] = date.value.split("-").map(Number);
  if (date.precision === "year") return String(y);
  if (date.precision === "month") return `${MONTHS[m - 1]} ${y}`;
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}

/** Milliseconds at midnight UTC on the first day a registry date covers ("2024-03" counts as Mar 1), for ordering. */
export function startOfDate(date: Pick<FlexDate, "value">): number {
  const [y, m = 1, d = 1] = date.value.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
}

/** The day of an ISO timestamp, as "Mar 5, 2024". */
export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "an unknown date";
  return formatDate({ value: iso.slice(0, 10), precision: "day" });
}

/** "brain metastases" -> "Brain metastases". */
export function capitalize(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** "PRIMARY_PURPOSE" -> "Primary purpose". */
export function humanize(code: string | null | undefined): string {
  return code ? capitalize(code.replaceAll("_", " ").toLowerCase()) : "";
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
}
