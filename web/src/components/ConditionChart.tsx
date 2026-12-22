import { useEffect, useMemo, useRef, useState } from "react";
import { layout, share, type Tree, type TreeNode } from "../data/conditionTree";
import { plural } from "../lib/format";

const HEIGHT = 640;
const CHAR = 7.1; // rough width of a character at the labels' size

function labelLines(node: TreeNode, width: number, height: number): string[] {
  if (height < 17) return [];
  const count = node.trials.toLocaleString("en-US");
  const twoLines = height >= 42;
  const room = Math.floor((width - 18) / CHAR) - (twoLines ? 0 : count.length + 2);
  if (room <= 5) return [];
  const label = node.label.length > room ? `${node.label.slice(0, room - 1).trimEnd()}…` : node.label;
  return twoLines ? [label, count] : [`${label}  ${count}`];
}

/** Broad groups on the left, narrower ones to the right. The page's table gives the same counts to keyboard and screen reader users. */
export function ConditionChart({ tree, focus, onPick }: { tree: Tree; focus: TreeNode; onPick: (n: TreeNode) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(960);
  const [hover, setHover] = useState<{ node: TreeNode; x: number; y: number } | null>(null);
  useEffect(() => {
    if (!ref.current || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => entry.contentRect.width && setWidth(entry.contentRect.width));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);

  const columns = width < 600 ? 3 : 4;
  const column = width / columns;
  // Small cell lung cancer's routes are drawn last, so their thin lines stay on top.
  const blocks = useMemo(() => {
    const onRoute = (n: TreeNode) => Number(tree.sclcRoutes.has(n.tree));
    return layout(tree, focus, HEIGHT, columns).sort((a, b) => onRoute(a.node) - onRoute(b.node));
  }, [tree, focus, columns]);

  return (
    <div className="tree-chart" ref={ref}>
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={`Chart of the condition groups inside ${focus.label}. The table below lists the same counts.`}
        onPointerLeave={() => setHover(null)}
      >
        {blocks.map(({ node, depth, y, height }) => {
          const route = depth > 0 && tree.sclcRoutes.has(node.tree);
          const kind = route ? "route" : depth === 0 ? "focus" : depth % 2 ? "odd" : "even";
          const drawn = Math.max(route ? 2 : 0.5, height - (height > 4 ? 2 : height > 2 ? 1 : 0));
          const x = depth * column;
          const lines = labelLines(node, column, height);
          return (
            <g key={node.tree} className={`tree-block ${kind}`}>
              <rect
                x={x}
                y={y}
                width={column - 2}
                height={drawn}
                rx={height > 12 ? 3 : 0}
                onPointerMove={(e) => setHover({ node, x: e.clientX, y: e.clientY })}
                onClick={() => {
                  setHover(null);
                  onPick(node === focus ? (node.parent ?? node) : node);
                }}
              />
              {lines.map((line, i) => (
                <text key={i} x={x + 8} y={lines.length > 1 ? y + 17 + 16 * i : y + height / 2 + 3.5}>
                  {line}
                </text>
              ))}
            </g>
          );
        })}
      </svg>
      {hover && (
        <div
          className="tree-tip small"
          style={{ left: Math.max(8, Math.min(hover.x + 14, window.innerWidth - 280)), top: hover.y > window.innerHeight - 120 ? hover.y - 90 : hover.y + 16 }}
        >
          <strong>{plural(hover.node.trials, "trial")}</strong>
          <div>{hover.node.label}</div>
          {hover.node.parent && <div>{share(hover.node.trials, hover.node.parent.trials)} of {hover.node.parent.label}</div>}
        </div>
      )}
    </div>
  );
}
