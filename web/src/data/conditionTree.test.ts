import { describe, expect, it } from "vitest";
import { readJson } from "../test/fixtures";
import { buildTree, findConditions, layout, pathTo, SCLC_ID, share } from "./conditionTree";

const tree = buildTree(readJson("condition_tree.json"));
const sclc = [...tree.byNumber.values()].filter((n) => n.id === SCLC_ID);

describe("condition tree", () => {
  it("places small cell lung cancer under lung cancer and cancer", () => {
    const route = pathTo(sclc.find((n) => n.tree.startsWith("C04"))!).map((n) => n.label);
    expect(route[0]).toBe("All conditions");
    expect(route).toEqual(expect.arrayContaining(["Neoplasms", "Lung Neoplasms", "Small Cell Lung Carcinoma"]));
  });

  it("marks every route to small cell lung cancer", () => {
    expect(sclc.length).toBeGreaterThan(1);
    for (const n of sclc) for (const step of pathTo(n).slice(1)) expect(tree.sclcRoutes).toContain(step.tree);
  });

  it("keeps blocks inside the chart and its columns, with small cell lung cancer's routes even when thin", () => {
    const blocks = layout(tree, tree.root, 640, 4);
    expect(Math.max(...blocks.map((b) => b.depth))).toBe(3);
    for (const b of blocks) expect(b.y + b.height).toBeLessThanOrEqual(640.001);
    for (const t of [...tree.sclcRoutes].filter((r) => r.split(".").length <= 3)) expect(blocks.map((b) => b.node.tree)).toContain(t);
  });

  it("finds a condition once, however many places it has", () => {
    const labels = findConditions(tree, "small cell lung").map((n) => n.label);
    expect(labels.filter((l) => l === "Small Cell Lung Carcinoma")).toHaveLength(1);
    expect(findConditions(tree, "a")).toEqual([]);
  });

  it("formats shares by size", () => {
    expect([share(17, 100), share(19, 1000), share(2, 1000), share(1, 1e6)]).toEqual(["17%", "1.9%", "0.20%", "<0.01%"]);
  });
});
