import { afterEach, describe, expect, it, vi } from "vitest";
import { loadIndex, loadStudy } from "./load";

const json = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));

describe("data loader", () => {
  const stubFetch = (...responses: Promise<Response>[]) => {
    const fetchFn = vi.fn();
    for (const r of responses) fetchFn.mockReturnValueOnce(r);
    vi.stubGlobal("fetch", fetchFn);
    return fetchFn;
  };
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("loadStudy returns null on 404", async () => {
    stubFetch(json({}, 404));
    expect(await loadStudy("NCT00000000")).toBeNull();
  });

  it("loadIndex resolves relative to the base URL", async () => {
    vi.stubEnv("BASE_URL", "/clinical-trials-previewer/"); // vite.config.ts's base; vitest serves from "/"
    const fetchFn = stubFetch(json({ studies: [] }));
    await loadIndex();
    expect(fetchFn).toHaveBeenCalledWith("/clinical-trials-previewer/data/index.json");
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
