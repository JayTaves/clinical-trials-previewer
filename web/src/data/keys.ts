/** Same normalization as the pipeline's sponsor_key: lowercased, trimmed, single-spaced. */
export function sponsorKey(name: string | null | undefined): string | null {
  const key = (name ?? "").trim().toLowerCase().replace(/\s+/g, " ");
  return key || null;
}

/** The study-list URL filtered by one param, e.g. listUrl("sponsor", "swog") -> "/?sponsor=swog". */
export function listUrl(param: string, value: string): string {
  return `/?${new URLSearchParams({ [param]: value }).toString()}`;
}
