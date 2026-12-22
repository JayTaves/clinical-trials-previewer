import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { DrugHistoryChart } from "../components/overview/DrugHistoryChart";
import { SettingChart } from "../components/overview/SettingChart";
import { loadAggregates, loadIndex } from "../data/load";
import type { Aggregates, IndexRow } from "../data/types";

/** Two charts over every small cell lung cancer study; each part links to exactly the studies it counts. */
export function OverviewPage() {
  const [rows, setRows] = useState<IndexRow[] | null>(null);
  const [aggregates, setAggregates] = useState<Aggregates | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    document.title = "Overview · Clinical Trials Previewer";
    Promise.all([loadIndex(), loadAggregates()])
      .then(([index, agg]) => {
        setRows(index.studies);
        setAggregates(agg);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <p role="alert">Couldn't load the studies: {error}</p>;
  if (!rows || !aggregates) return <p role="status">Loading the overview…</p>;
  const sclc = rows.filter((r) => r.in_universe).length;
  return (
    <div className="overview">
      <h1>How small cell lung cancer trials split up</h1>
      <p className="lead">
        These charts count all {sclc.toLocaleString("en-US")} small cell lung cancer studies on this site, the whole
        set ClinicalTrials.gov lists. Stage and line of treatment are read from each record by AI, with a quote as
        evidence (<Link to="/data-processing?section=setting">how</Link>); drug classes come from drug codes and drug names, without AI. Every
        number links to the studies it counts. <Link to="/">Browse all studies →</Link>
      </p>
      <SettingChart rows={rows} />
      <DrugHistoryChart rows={rows} />
    </div>
  );
}
