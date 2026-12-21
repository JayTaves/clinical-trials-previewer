# Clinical Trials Previewer

A static site that makes small-cell lung cancer (SCLC) clinical trials easier to understand: what each trial tests, how far along it is, and who can join, with links to related trials.

- `pipeline/`: an offline Python pipeline that fetches records from the ClinicalTrials.gov API, normalizes them, adds LLM-generated summaries, structured eligibility criteria and tags, and writes JSON files for the site.
- `web/`: the static React site (coming in Milestone 4), served from GitHub Pages.
- `docs/`: design notes, the implementation plan, and LLM cost estimates.

## Running the pipeline

Requires [uv](https://docs.astral.sh/uv/) (Python 3.12 is installed automatically).

```bash
uv run python -m pipeline --help
uv run pytest
```

Enrichment calls the Claude API. Sign in with `ant auth login` (a Claude Console account) or set `ANTHROPIC_API_KEY`.

## Data source and attribution

Study data from [ClinicalTrials.gov](https://clinicaltrials.gov), a database of the U.S. National Library of Medicine. This project refreshes data periodically and may not reflect the latest records, so always check the official record (linked on each study). We changed the data's format and added derived fields, including AI-generated summaries, which are labeled as such; the site's Data processing page lists every change. Contact details from the records are not stored.

Provided without warranty; not medical advice. Not affiliated with or endorsed by NLM or NIH.

## License

The code is released under the [MIT License](LICENSE). The MIT license covers the code, not ClinicalTrials.gov data.
