import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, expect } from "vitest";
import type { AxeMatchers } from "vitest-axe";
import * as matchers from "vitest-axe/matchers";
import { clearDataCache } from "../data/load";

declare module "vitest" {
  interface Assertion<R, T> extends AxeMatchers {}
}

expect.extend(matchers);
afterEach(() => {
  cleanup();
  clearDataCache();
});
