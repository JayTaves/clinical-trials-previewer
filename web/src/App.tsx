import { useEffect, useState, type FormEvent } from "react";
import { Link, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { Footer } from "./components/Footer";
import { loadAggregates } from "./data/load";
import { ConditionTreePage } from "./pages/ConditionTreePage";
import { DataProcessing } from "./pages/DataProcessing";
import { IndexPage } from "./pages/IndexPage";
import { OverviewPage } from "./pages/OverviewPage";
import { StudyPage } from "./pages/StudyPage";

function Lookup() {
  const navigate = useNavigate();
  const [value, setValue] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const id = value.trim().toUpperCase();
    if (id) navigate(`/study/${encodeURIComponent(id)}`); // the study page says if it isn't a valid ID
    setValue("");
  };
  return (
    <form className="lookup" onSubmit={submit} role="search" aria-label="Open any study">
      <label htmlFor="lookup">Open any study by ID</label>
      <input id="lookup" placeholder="NCT01234567" value={value} onChange={(e) => setValue(e.target.value)} />
      <button type="submit">Open</button>
    </form>
  );
}

function NotFound() {
  useEffect(() => {
    document.title = "Page not found · Clinical Trials Previewer";
  }, []);
  return <p>Page not found. <Link to="/">Back to all studies</Link></p>;
}

export default function App() {
  const [dataTimestamp, setDataTimestamp] = useState<string | null>(null);
  useEffect(() => {
    loadAggregates()
      .then((a) => setDataTimestamp(a.data_timestamp))
      .catch(() => undefined);
  }, []);
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="site-header">
        <Link to="/" className="site-name">
          Clinical Trials Previewer
        </Link>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Studies
          </NavLink>
          <NavLink to="/overview">Overview</NavLink>
          <NavLink to="/condition-tree">Condition tree</NavLink>
          <NavLink to="/data-processing">Data processing</NavLink>
        </nav>
        <Lookup />
      </header>
      <main id="main" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<IndexPage />} />
          <Route path="/study/:nct" element={<StudyPage />} />
          <Route path="/overview" element={<OverviewPage />} />
          <Route path="/condition-tree" element={<ConditionTreePage />} />
          <Route path="/data-processing" element={<DataProcessing />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
      <Footer dataTimestamp={dataTimestamp} />
    </>
  );
}
