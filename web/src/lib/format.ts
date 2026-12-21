import type { FlexDate } from "../data/types";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** A registry date at the precision it was registered: "2024", "Mar 2024" or "Mar 5, 2024". */
export function formatDate(date: FlexDate): string {
  const [y, m, d] = date.value.split("-").map(Number);
  if (date.precision === "year") return String(y);
  if (date.precision === "month") return `${MONTHS[m - 1]} ${y}`;
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}

export function dateTime(date: FlexDate): number {
  const [y, m = 1, d = 1] = date.value.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "an unknown date";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}

/** "PRIMARY_PURPOSE" -> "Primary purpose". */
export function humanize(code: string | null | undefined): string {
  if (!code) return "";
  const s = code.replaceAll("_", " ").toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
}
