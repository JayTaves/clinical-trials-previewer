// Labels inside the line-of-treatment segments must meet 4.5:1 contrast in light and dark mode.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync("src/index.css", "utf8"); // tests run from web/
const darkStart = css.indexOf("@media (prefers-color-scheme: dark)");
const tokens = (part: string) => Object.fromEntries([...part.matchAll(/(--[\w-]+):\s*(#[0-9a-f]{6}|#fff\b)/gi)].map((m) => [m[1], m[2]]));
const light = tokens(css.slice(0, darkStart));
const dark = { ...light, ...tokens(css.slice(darkStart, css.indexOf("\n}\n", darkStart))) };

function lum(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a: string, b: string) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

/** The text colour the stylesheet gives `.seg-<kind>`: the last rule naming it, else `.seg-line`'s white. */
function textColor(kind: string, t: Record<string, string>) {
  let color = "#fff";
  for (const m of css.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    const color_ = /(?:^|;)\s*color:\s*([^;]+)/.exec(m[2])?.[1].trim();
    if (color_ && m[1].split(",").some((s) => s.trim() === `.seg-${kind}` || s.trim() === ".seg-line")) {
      if (m[1].split(",").some((s) => s.trim() === `.seg-${kind}`) || color === "#fff") color = color_;
    }
  }
  const v = /var\((--[\w-]+)\)/.exec(color);
  const hex = v ? t[v[1]] : color;
  return hex === "#fff" ? "#ffffff" : hex;
}

describe("line segment labels", () => {
  const kinds: [string, string][] = [["first_line", "--line-first"], ["maintenance", "--line-maint"],
    ["relapsed", "--line-relapsed"], ["more_than_one", "--line-multi"], ["not_stated", "--line-unstated"]];
  for (const [mode, t] of [["light", light], ["dark", dark]] as const) {
    it.each(kinds)(`%s meets 4.5:1 in ${mode} mode`, (kind, token) => {
      expect(contrast(textColor(kind, t), t[token])).toBeGreaterThanOrEqual(4.5);
    });
  }
});
