import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { DERIVED_FIELDS } from "../data/derivedFields";
import { loadAggregates, loadTaxonomy } from "../data/load";
import type { Aggregates, Taxonomy } from "../data/types";
import { capitalize, formatTimestamp } from "../lib/format";

export function DataProcessing() {
  const [aggregates, setAggregates] = useState<Aggregates | null>(null);
  const [taxonomy, setTaxonomy] = useState<Taxonomy | null>(null);
  useEffect(() => {
    document.title = "Data processing · Clinical Trials Previewer";
    loadAggregates().then(setAggregates).catch(() => undefined);
    loadTaxonomy().then(setTaxonomy).catch(() => undefined);
  }, []);
  const types = taxonomy ? [...new Set(taxonomy.tags.map((t) => t.type))] : [];
  const [params] = useSearchParams();
  const section = params.get("section");
  useEffect(() => {
    if (section) document.getElementById(section)?.scrollIntoView();
  }, [section]);

  return (
    <article className="prose-page">
      <h1>How this data was made</h1>

      <h2>Source</h2>
      <p>
        Every study comes from the ClinicalTrials.gov API (version 2){aggregates ? `, as of ${formatTimestamp(aggregates.data_timestamp)}` : ""}.
        The set is every study whose conditions map to the MeSH term “Small Cell Lung Carcinoma”
        {aggregates ? ` (${aggregates.universe_count.toLocaleString("en-US")} studies)` : ""}. Counts on the overview
        use all of them, and every one of them is cached here in full. A few studies were added by hand on top of that
        set: studies of other cancers that test a treatment also studied in small cell lung cancer. Those are labelled “Not small cell
        lung cancer” and left out of the overview counts. Any other study ID is fetched live from ClinicalTrials.gov
        when you open it.
      </p>
      <p>
        The <Link to="/condition-tree">condition tree</Link> counts every trial in the registry, not only this set. It
        places each trial by the MeSH conditions ClinicalTrials.gov tagged it with, using the National Library of
        Medicine's MeSH tree.
      </p>

      <h2>Privacy</h2>
      <p>
        Names, phone numbers and email addresses of people (study contacts, investigators, officials) are removed
        before anything is stored, and email addresses are removed from all free text. Organizations and site
        locations are kept.
      </p>

      <h2 id="derived-fields">Fields this site adds</h2>
      <p>Everything else is the registry's own data, reformatted. These fields are computed:</p>
      {/* Its own scroll box: on a narrow screen the table scrolls, not the page. */}
      <div className="table-scroll" role="region" aria-labelledby="derived-fields" tabIndex={0}>
        <table className="derived">
          <thead>
            <tr>
              <th scope="col">Field</th>
              <th scope="col">How it's computed</th>
            </tr>
          </thead>
          <tbody>
            {DERIVED_FIELDS.map((f) => (
              <tr key={f.key}>
                <td>
                  <code>{f.field}</code>
                </td>
                <td>{f.how}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2>AI-generated content</h2>
      <p>
        For {aggregates ? aggregates.enriched_count : "a selection of"} studies, Claude wrote three things, each labeled on
        the study page as AI output:
      </p>
      <ul>
        <li>
          <strong>A one-question summary</strong> in plain language, by <code>claude-opus-5-5</code>. Code checks
          length, overclaiming words (such as “cure” or “breakthrough”) and unexplained acronyms; a second call, to{" "}
          <code>claude-sonnet-5-6</code>, scores it for faithfulness to the record.
        </li>
        <li>
          <strong>Structured eligibility criteria</strong>, by <code>claude-opus-5-5</code>. The registry text is split
          into lines by code, and the model turns each into a typed criterion tied to its line: it either quotes the
          line's exact words, which code checks, or, in the newest format, names the line and code fills in its text.
          Each criterion is then linked to a shared concept list (about 170 requirements such as “brain metastases” or
          “absolute neutrophil count”), so the same requirement groups across studies however it is worded; specific
          drugs are linked to standard drug ids (RxNorm or the NCI Thesaurus) rather than listed by hand. Criteria also
          record qualifiers (such as “untreated”), time windows, who a rule applies to and either/or alternatives.
        </li>
        <li>
          <strong>Tags</strong> from a fixed list (below), by <code>claude-sonnet-5-6</code>, each with a quote as
          evidence. The model can propose new tags, which a person reviews before any are added.
        </li>
      </ul>
      <p>
        When a check fails, the model gets up to two chances to fix its answer; results that still fail aren't
        shown. Results the model marked as uncertain are shown but flagged for human review. AI output can be wrong:
        the official record is always linked.
      </p>

      <h2 id="ai-summaries">How AI summaries are made</h2>
      <p>
        Each summary is written by Claude from the registry's title, brief summary and detailed description, as one
        question a patient might ask about the study. Code then checks it for length, overclaiming words and
        unexplained jargon, and a second model call scores how faithful it is to the record, from 1 to 5. A summary
        that fails a check gets up to two chances to fix the specific problem; one that still fails isn't shown. On
        each study page the summary's help tip gives the model, the date it was written and its faithfulness score,
        and a switch shows the registry's own summary instead. The summary can still be wrong: the official record is
        the source of truth.
      </p>

      <h2 id="setting">Stage, line of treatment and drug class</h2>
      <p>
        The <Link to="/overview">Overview</Link> charts and the study list's stage and line filters come from one AI
        step run on every small cell lung cancer study. Claude reads the title, conditions, keywords, summary and
        eligibility criteria and says which stage the trial enrols (limited, extensive, either, or not stated) and
        which line of treatment (first-line, maintenance, relapsed, more than one, or not stated). Every label
        carries a quote from the record, and code checks that the quote is really there. Studies that don't treat
        or follow treatment of the cancer, such as screening or tissue-only studies, are counted as "Not a treatment
        study". When the record doesn't say, the label is "not stated" rather than a guess. Who can enrol decides the
        line: a trial that enrols untreated people and later moves them to maintenance counts as first-line.
      </p>
      <p>
        Drug classes are not AI. Each listed drug is matched, in order, to the tag list's drug lists, the WHO drug
        classification (ATC codes, from RxNorm), keywords such as "platinum", and the stems drug names are built from
        ("-tinib" for kinase inhibitors, "-limab" for checkpoint antibodies, "-tecan" for chemotherapy). Most drugs
        in these trials are investigational and have no WHO code yet, so the stems place many of them. The classes
        are platinum chemotherapy, other chemotherapy, checkpoint inhibitors, DLL3-targeted drugs, other targeted
        drugs or antibodies, radiation, and other drugs, which includes supportive care such as anti-nausea drugs. A
        study that tests several kinds counts in each. Combination names such as "cisplatin/etoposide" are split into
        their drugs first.
      </p>

      <h2>Known gaps in the source data</h2>
      <ul>
        <li>
          About one in nine cached records (mostly 1997–2012) use an older format with headings such as “DISEASE
          CHARACTERISTICS” instead of inclusion and exclusion lists. For those, the AI chose whether each criterion
          lets people join or rules them out, and the study page says how many criteria that applies to.
        </li>
        <li>
          Studies with status “Unknown” haven't been confirmed by their sponsor in over two years; their dates and
          status may be out of date.
        </li>
        <li>
          Estimated dates and participant counts are the sponsor's plans, and are marked as estimated wherever shown.
        </li>
        <li>Phases apply only to drug and biologic studies; device, radiation and behavioral studies are “Not phased”.</li>
      </ul>

      {taxonomy && (
        <>
          <h2>Tag list (version {taxonomy.version})</h2>
          {types.map((type) => (
            <section key={type}>
              <h3>{capitalize(type)}</h3>
              <dl className="kv taxonomy">
                {taxonomy.tags
                  .filter((t) => t.type === type && t.status === "active")
                  .map((t) => (
                    <div key={t.id}>
                      <dt>{t.label}</dt>
                      <dd>{t.definition}</dd>
                    </div>
                  ))}
              </dl>
            </section>
          ))}
        </>
      )}
    </article>
  );
}
