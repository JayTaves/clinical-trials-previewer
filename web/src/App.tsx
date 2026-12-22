import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from "react";
import { Link, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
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

/**
 * When the page (not just its query) changes: scroll to the top and move focus to the new page's heading, so the
 * page opens at its start and screen readers announce it. Pages load their data, so the heading may appear a little
 * later; keep looking until it does, unless the reader has moved focus themselves. A link to a section of a page
 * (`?section=`) scrolls there instead.
 */
function usePageChangeFocus() {
  const { pathname, search } = useLocation();
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    if (new URLSearchParams(search).has("section")) return;
    window.scrollTo(0, 0);
    const main = document.getElementById("main");
    main?.focus({ preventScroll: true });
    const deadline = Date.now() + 3000;
    let timer = 0;
    let placed: HTMLElement | null = null;
    const step = () => {
      const active = document.activeElement;
      // Ours to place: nothing focused, main (before a heading appears), or the heading we placed was replaced as
      // the page's data loaded. Once the reader moves focus themselves (Skip to content included), stop.
      const lost = !active || active === document.body;
      const waiting = lost || (active === main && !placed);
      const heading = document.querySelector<HTMLElement>("main h1");
      if (heading && waiting) {
        heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
        placed = heading;
      }
      if (Date.now() < deadline && (waiting || active === placed)) timer = window.setTimeout(step, 50);
    };
    step();
    return () => window.clearTimeout(timer);
  }, [pathname]); // eslint-disable-line react-hooks/exhaustive-deps -- a query change alone is not a new page
}

/** The site's URLs live after `#`, so a plain `href="#main"` would be read as a page called "main". */
function skipToMain(e: MouseEvent<HTMLAnchorElement>) {
  e.preventDefault();
  const main = document.getElementById("main");
  main?.focus();
  main?.scrollIntoView?.();
}

function NotFound() {
  useEffect(() => {
    document.title = "Page not found · Clinical Trials Previewer";
  }, []);
  return <p>Page not found. <Link to="/">Back to all studies</Link></p>;
}

export default function App() {
  usePageChangeFocus();
  const [dataTimestamp, setDataTimestamp] = useState<string | null>(null);
  useEffect(() => {
    loadAggregates()
      .then((a) => setDataTimestamp(a.data_timestamp))
      .catch(() => undefined);
  }, []);
  return (
    <>
      <a className="skip" href="#main" onClick={skipToMain}>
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
