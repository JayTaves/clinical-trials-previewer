import { readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DERIVED_FIELDS } from "./derivedFields";
import { dataUrl, loadIndex, loadStudy } from "./load";

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));

describe("data loader", () => {
  const stubFetch = (...responses: Promise<Response>[]) => {
    const fetchFn = vi.fn();
    for (const r of responses) fetchFn.mockReturnValueOnce(r);
    vi.stubGlobal("fetch", fetchFn);
    return fetchFn;
  };
  afterEach(() => vi.unstubAllGlobals());

  it("loadStudy returns null on 404", async () => {
    stubFetch(json({}, 404));
    expect(await loadStudy("NCT00000000")).toBeNull();
  });

  it("loadIndex resolves relative to the base URL", async () => {
    const fetchFn = stubFetch(json({ studies: [] }));
    await loadIndex();
    expect(fetchFn).toHaveBeenCalledWith(`${import.meta.env.BASE_URL}data/index.json`);
    expect(dataUrl("index.json").endsWith("/data/index.json")).toBe(true);
  });

  it("treats an HTML fallback page as a missing file", async () => {
    stubFetch(Promise.resolve(new Response("<!doctype html>", { status: 200, headers: { "content-type": "text/html" } })));
    expect(await loadStudy("NCT00000000")).toBeNull();
  });

  it("loads each file once", async () => {
    const fetchFn = stubFetch(json({ studies: [] }));
    await loadIndex();
    await loadIndex();
    expect(fetchFn).toHaveBeenCalledTimes(1);
  });

  it("doesn't cache a missing file, so a later request can find it", async () => {
    stubFetch(json({}, 404), json({ study: {} }));
    expect(await loadStudy("NCT00000001")).toBeNull();
    expect(await loadStudy("NCT00000001")).toEqual({ study: {} });
  });

  it("throws a readable error on a server error, and tries again next time", async () => {
    stubFetch(json({}, 500), json({ studies: [] }));
    await expect(loadIndex()).rejects.toThrow("HTTP 500");
    expect(await loadIndex()).toEqual({ studies: [] });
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
