import type { ConditionNode, ConditionTree } from "./types";

/** MeSH id of small cell lung carcinoma, the condition this site is about. */
export const SCLC_ID = "D055752";

export interface TreeNode extends ConditionNode {
  parent: TreeNode | null;
  /** Largest first. */
  children: TreeNode[];
}

export interface Tree {
  root: TreeNode;
  byNumber: Map<string, TreeNode>;
  /** Tree numbers of every small cell lung cancer place and everything above them. */
  sclcRoutes: Set<string>;
}

export function buildTree(file: ConditionTree): Tree {
  const root: TreeNode = {
    tree: "", id: "", label: "All conditions", trials: file.total - file.untagged - file.outside, direct: 0,
    parent: null, children: [],
  };
  const byNumber = new Map<string, TreeNode>(file.nodes.map((n) => [n.tree, { ...n, parent: null, children: [] }]));
  for (const node of byNumber.values()) {
    const dot = node.tree.lastIndexOf(".");
    node.parent = (dot > 0 ? byNumber.get(node.tree.slice(0, dot)) : undefined) ?? root;
    node.parent.children.push(node);
  }
  for (const node of [root, ...byNumber.values()]) node.children.sort((a, b) => b.trials - a.trials);
  const sclcRoutes = new Set<string>();
  for (const node of byNumber.values()) if (node.id === SCLC_ID) for (const n of pathTo(node)) if (n !== root) sclcRoutes.add(n.tree);
  return { root, byNumber, sclcRoutes };
}

/** The node and everything above it, from the root down. */
export function pathTo(node: TreeNode): TreeNode[] {
  const path: TreeNode[] = [];
  for (let n: TreeNode | null = node; n; n = n.parent) path.unshift(n);
  return path;
}

/** Conditions whose name contains the text, most trials first; one entry each, at its largest place. */
export function findConditions(tree: Tree, text: string, limit = 8): TreeNode[] {
  const q = text.trim().toLowerCase();
  if (q.length < 2) return [];
  const best = new Map<string, TreeNode>();
  for (const node of tree.byNumber.values()) {
    if (node.label.toLowerCase().includes(q) && node.trials > (best.get(node.id)?.trials ?? 0)) best.set(node.id, node);
  }
  return [...best.values()].sort((a, b) => b.trials - a.trials).slice(0, limit);
}

export interface Block {
  node: TreeNode;
  depth: number;
  y: number;
  height: number;
}

/**
 * The chart's blocks: the focused node at full height, with narrower groups in columns to its right. Groups overlap
 * (a trial can have several conditions), so children are scaled to share their parent's height; trials with nothing
 * narrower leave blank space. Blocks too thin to see are left out, except small cell lung cancer's routes.
 */
export function layout(tree: Tree, focus: TreeNode, height: number, columns: number): Block[] {
  const blocks: Block[] = [];
  const place = (node: TreeNode, depth: number, y: number, h: number) => {
    blocks.push({ node, depth, y, height: h });
    if (depth + 1 >= columns) return;
    const sum = node.children.reduce((total, c) => total + c.trials, node.direct);
    let top = y;
    for (const child of node.children) {
      const share = (h * child.trials) / sum;
      if (share >= 1.5 || tree.sclcRoutes.has(child.tree)) place(child, depth + 1, top, share);
      top += share;
    }
  };
  place(focus, 0, 0, height);
  return blocks;
}

/** "17%", "1.9%", "0.20%" or "<0.01%". */
export function share(part: number, whole: number): string {
  const v = (100 * part) / whole;
  return `${v >= 10 ? v.toFixed(0) : v >= 1 ? v.toFixed(1) : v >= 0.01 ? v.toFixed(2) : "<0.01"}%`;
}
