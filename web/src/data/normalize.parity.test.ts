import { readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { fetchLive, LIVE_FIELDS } from "./live";
import { normalize } from "./normalize";

const FIXTURES = resolve("../tests/fixtures"); // tests run from web/
const read = (path: string) => JSON.parse(readFileSync(join(FIXTURES, path), "utf8"));

describe("parity with the Python normalizer", () => {
  const files = readdirSync(join(FIXTURES, "raw")).filter((f) => f.endsWith(".json"));
  it("has fixtures", () => expect(files.length).toBeGreaterThanOrEqual(7));
  for (const file of files) {
    it(`normalize(raw) deep-equals the Python golden output: ${file}`, () => {
      expect(normalize(read(`raw/${file}`))).toEqual(read(`normalized/${file}`));
    });
  }

  it("redacts emails and drops contacts", () => {
    const raw = read(`raw/${files[0]}`);
    raw.protocolSection.descriptionModule.briefSummary = "Write to trials@example.org for details.";
    raw.protocolSection.contactsLocationsModule = { centralContacts: [{ name: "A" }], locations: [{ country: "US", contacts: [{ name: "B" }] }] };
    const study = normalize(raw);
    expect(study.brief_summary).toBe("Write to [email removed] for details.");
    expect(JSON.stringify(study)).not.toContain('"B"');
  });
});

describe("fetchLive", () => {
  it("maps 404 to not_found", async () => {
    const fetchFn = vi.fn(async () => new Response("{}", { status: 404 })) as unknown as typeof fetch;
    expect(await fetchLive("NCT00000000", fetchFn)).toEqual({ kind: "not_found" });
  });

  it("maps a network error to error", async () => {
    const fetchFn = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }) as unknown as typeof fetch;
    expect((await fetchLive("NCT00000000", fetchFn)).kind).toBe("error");
  });

  it("requests only the needed fields", async () => {
    const raw = read(`raw/${readdirSync(join(FIXTURES, "raw"))[0]}`);
    const fetchFn = vi.fn(async (_url: string) => new Response(JSON.stringify(raw))) as unknown as typeof fetch;
    const result = await fetchLive("NCT06590857", fetchFn);
    expect(result.kind).toBe("ok");
    const url = new URL((fetchFn as unknown as { mock: { calls: string[][] } }).mock.calls[0][0]);
    expect(url.pathname).toBe("/api/v2/studies/NCT06590857");
    expect(url.searchParams.get("fields")).toBe(LIVE_FIELDS);
  });
});
