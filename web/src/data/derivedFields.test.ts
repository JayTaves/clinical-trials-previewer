import { readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { DERIVED_FIELDS } from "./derivedFields";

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
