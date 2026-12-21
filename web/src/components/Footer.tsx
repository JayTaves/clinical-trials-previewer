import { Link } from "react-router-dom";
import { formatTimestamp } from "../lib/format";

export function Footer({ dataTimestamp }: { dataTimestamp: string | null | undefined }) {
  return (
    <footer className="site-footer">
      <p>
        Study data from <a href="https://clinicaltrials.gov">ClinicalTrials.gov</a>, a database of the U.S. National
        Library of Medicine, as of {formatTimestamp(dataTimestamp)}. Records may have changed since then, so always
        check the official record linked on each study. We changed the data's format and added derived fields,
        including AI-generated summaries, which are labeled; <Link to="/data-processing">Data processing</Link> lists
        every change. Contact details from the records are not stored.
      </p>
      <p>Provided without warranty; not medical advice. Not affiliated with or endorsed by NLM or NIH.</p>
    </footer>
  );
}
