import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchLive, LIVE_FIELDS } from "./live";

const stubFetch = (impl: (url: string) => Promise<Response>) => {
  const fetchFn = vi.fn(impl);
  vi.stubGlobal("fetch", fetchFn);
  return fetchFn;
};

describe("fetchLive", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("maps 404 to not_found", async () => {
    stubFetch(async () => new Response("{}", { status: 404 }));
    expect(await fetchLive("NCT00000000")).toEqual({ kind: "not_found" });
  });

  it("maps a network error to error", async () => {
    stubFetch(async () => {
      throw new TypeError("Failed to fetch");
    });
    expect((await fetchLive("NCT00000000")).kind).toBe("error");
  });

  it("maps a server error to error, with the status", async () => {
    stubFetch(async () => new Response("", { status: 500 }));
    expect(await fetchLive("NCT00000000")).toEqual({ kind: "error", message: expect.stringContaining("HTTP 500") });
  });

  it("maps a body that isn't JSON to error", async () => {
    stubFetch(async () => new Response("<html>"));
    expect(await fetchLive("NCT00000000")).toEqual({ kind: "error", message: expect.stringContaining("couldn't read") });
  });

  it("requests only the needed fields", async () => {
    const raw = readFileSync(resolve("../tests/fixtures/raw/NCT06590857.json"), "utf8"); // tests run from web/
    const fetchFn = stubFetch(async () => new Response(raw));
    expect((await fetchLive("NCT06590857")).kind).toBe("ok");
    const url = new URL(fetchFn.mock.calls[0][0]);
    expect(url.pathname).toBe("/api/v2/studies/NCT06590857");
    expect(url.searchParams.get("fields")).toBe(LIVE_FIELDS);
  });
});
