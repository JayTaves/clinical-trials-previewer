import { readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { DERIVED_FIELDS } from "./derivedFields";
import { dataUrl, loadIndex, loadStudy } from "./load";

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));

describe("data loader", () => {
  it("loadStudy returns null on 404", async () => {
    const fetchFn = vi.fn(() => json({}, 404)) as unknown as typeof fetch;
    expect(await loadStudy("NCT00000000", fetchFn)).toBeNull();
  });

  it("loadIndex resolves relative to the base URL", async () => {
    const fetchFn = vi.fn(() => json({ studies: [] })) as unknown as typeof fetch;
    await loadIndex(fetchFn);
    expect(fetchFn).toHaveBeenCalledWith(`${import.meta.env.BASE_URL}data/index.json`);
    expect(dataUrl("index.json").endsWith("/data/index.json")).toBe(true);
  });

  it("treats an HTML fallback page as a missing file", async () => {
    const fetchFn = vi.fn(async () => new Response("<!doctype html>", { status: 200, headers: { "content-type": "text/html" } })) as unknown as typeof fetch;
    expect(await loadStudy("NCT00000000", fetchFn)).toBeNull();
  });

  it("throws a readable error on a server error", async () => {
    const fetchFn = vi.fn(() => json({}, 500)) as unknown as typeof fetch;
    await expect(loadIndex(fetchFn)).rejects.toThrow("HTTP 500");
  });
});

describe("derived fields", () => {
  it("lists every schema property marked x-derived", () => {
    const dir = resolve("../data/processed/schema"); // tests run from web/
    const marked = new Set<string>();
    for (const file of readdirSync(dir)) {
      const schema = JSON.parse(readFileSync(join(dir, file), "utf8"));
      for (const [name, def] of Object.entries<{ properties?: Record<string, { "x-derived"?: boolean }> }>(
        schema.$defs ?? {},
      )) {
        for (const [prop, spec] of Object.entries(def.properties ?? {})) {
          if (spec["x-derived"]) marked.add(`${name}.${prop}`);
        }
      }
    }
    expect(marked.size).toBeGreaterThan(10);
    expect([...marked].sort()).toEqual(DERIVED_FIELDS.map((f) => f.key).sort());
  });
});
