import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ConditionChart } from "../components/ConditionChart";
import { buildTree, findConditions, pathTo, share, type TreeNode } from "../data/conditionTree";
import { loadConditionTree } from "../data/load";
import type { ConditionTree } from "../data/types";
import { formatTimestamp } from "../lib/format";

const FIRST_ROWS = 15;

export function ConditionTreePage() {
  const [file, setFile] = useState<ConditionTree | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null); // the group whose full table is shown
  const [params, setParams] = useSearchParams();

  useEffect(() => {
    document.title = "Condition tree · Clinical Trials Previewer";
    let cancelled = false;
    loadConditionTree()
      .then((f) => !cancelled && setFile(f))
      .catch((e: unknown) => !cancelled && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      cancelled = true;
    };
  }, []);

  const tree = useMemo(() => (file ? buildTree(file) : null), [file]);
  const found = useMemo(() => (tree ? findConditions(tree, query) : []), [tree, query]);

  if (error) return <p role="alert">Couldn't load the condition tree: {error}</p>;
  if (!file || !tree) return <p role="status">Loading the condition tree…</p>;

  // The open group is in the URL, so Back steps out of it and links to it work. An unknown one opens the whole tree.
  const focus = tree.byNumber.get(params.get("at") ?? "") ?? tree.root;
  const open = (node: TreeNode) => {
    setQuery("");
    if (node !== focus) setParams(node.tree ? { at: node.tree } : {});
  };
  const showAll = expanded === focus.tree || focus.children.length <= FIRST_ROWS;
  const rows = showAll ? focus.children : focus.children.slice(0, FIRST_ROWS);

  return (
    <div>
      <h1>Where small cell lung cancer fits in</h1>
      <p className="chart-question">
        <strong>Question:</strong> How big a share of all registered trials is small cell lung cancer, and what sits
        next to it?
      </p>
      <p className="lead">
        While building a clinical trial explorer for small cell lung cancer (SCLC), I was curious how it fits into the
        bigger picture. This tree groups the trials on ClinicalTrials.gov by condition, from broad categories down to
        specific diseases like SCLC.
      </p>

      <h2>Explore the whole tree</h2>
      <p className="muted small tree-help">
        Broad groups are on the left, and narrower ones open to the right. A taller block means more trials, and blank
        space beside a block is trials with no narrower group. Red marks every route to small cell lung cancer. Select a
        block to zoom in.
      </p>
      <form className="tree-controls search" role="search" aria-label="Find a condition" onSubmit={(e) => e.preventDefault()}>
        <label htmlFor="tree-search">Find a condition</label>
        <div className="tree-controls-row">
          <input id="tree-search" type="search" autoComplete="off" placeholder="e.g. asthma" value={query} onChange={(e) => setQuery(e.target.value)} />
          <button type="button" disabled={!focus.parent} onClick={() => focus.parent && open(focus.parent)}>Up one level</button>
          <button type="button" disabled={!focus.parent} onClick={() => open(tree.root)}>All conditions</button>
        </div>
      </form>
      {query.trim().length >= 2 && (
        found.length ? (
          <ul className="tree-found" aria-label="Matching conditions">
            {found.map((n) => (
              <li key={n.tree}>
                <button type="button" className="link-button" onClick={() => open(n)}>{n.label}</button>{" "}
                <span className="muted small">{n.trials.toLocaleString("en-US")}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted small" role="status">No match. The tree uses MeSH names, such as “Neoplasms” for cancer.</p>
        )
      )}

      <nav aria-label="Position in the tree">
        <ol className="tree-path small">
          {pathTo(focus).map((n) => (
            <li key={n.tree}>
              {n === focus ? <strong aria-current="location">{n.label}</strong> : <button type="button" className="link-button" onClick={() => open(n)}>{n.label}</button>}
            </li>
          ))}
        </ol>
      </nav>
      <ConditionChart tree={tree} focus={focus} onPick={open} />

      <h2>{focus.children.length ? `Groups inside ${focus.label}` : `${focus.label} has no narrower groups`}</h2>
      <table className="tree-table">
        <thead>
          <tr>
            <th scope="col">Group</th>
            <th scope="col">Trials</th>
            <th scope="col">Share of group</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((n) => (
            <tr key={n.tree} className={tree.sclcRoutes.has(n.tree) ? "route" : undefined}>
              <th scope="row"><button type="button" className="link-button" onClick={() => open(n)}>{n.label}</button></th>
              <td>{n.trials.toLocaleString("en-US")}</td>
              <td>{share(n.trials, focus.trials)}</td>
            </tr>
          ))}
          {focus.direct > 0 && (
            <tr>
              <th scope="row">No narrower group given</th>
              <td>{focus.direct.toLocaleString("en-US")}</td>
              <td>{share(focus.direct, focus.trials)}</td>
            </tr>
          )}
        </tbody>
      </table>
      {!showAll && <button type="button" onClick={() => setExpanded(focus.tree)}>Show all {focus.children.length}</button>}

      <p className="muted small tree-help">
        Trials come from ClinicalTrials.gov ({formatTimestamp(file.data_timestamp)}), and the condition groups come from
        MeSH, the U.S. National Library of Medicine's medical vocabulary. {share(file.untagged, file.total)} of trials
        have no condition tag, so they aren't in the tree.
      </p>
    </div>
  );
}
