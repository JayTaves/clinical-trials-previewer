# Clinical Trials Previewer

A static site that makes small-cell lung cancer (SCLC) clinical trials easier to understand: what each trial tests, how far along it is, and who can join, with links to related trials.

- `pipeline/`: an offline Python pipeline that fetches records from the ClinicalTrials.gov API, normalizes them, adds LLM-generated summaries, structured eligibility criteria and tags, and writes JSON files for the site.
- `web/`: the static React site (Vite + TypeScript), served from GitHub Pages.

## Running it

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.12) and Node 22 or later.

```bash
uv run python -m pipeline build      # data/raw + data/llm-cache -> data/processed and web/public/data
cd web && npm install && npm run dev
```

The raw records (`data/raw/ctgov/`) and the AI results (`data/llm-cache/`) are committed, so `build` needs no
network and no API key. Pushing to `main` runs the same steps in GitHub Actions and deploys to Pages
(`.github/workflows/pages.yml`).

Tests: `uv run pytest` and `cd web && npm test` (the web tests read `data/processed/`, so run `build` first).

### Refreshing the data

```bash
uv run python -m pipeline fetch      # re-download from ClinicalTrials.gov (about 3 minutes)
uv run python -m pipeline enrich --dry-run   # cost estimate; makes no calls
uv run python -m pipeline enrich     # Claude API: summaries, eligibility, tags for the sample
uv run python -m pipeline review     # Markdown report of flags, fit issues and proposed tags
```

Enrichment calls the Claude API. Sign in with `ant auth login` (a Claude Console account) or set
`ANTHROPIC_API_KEY`. Results are cached by input hash, so unchanged studies aren't re-sent. After changing
`pipeline/models.py`, run `build` and then `npm run gen:types` in `web/` to regenerate the TypeScript types.

## Data source and attribution

Study data from [ClinicalTrials.gov](https://clinicaltrials.gov), a database of the U.S. National Library of Medicine. This project refreshes data periodically and may not reflect the latest records, so always check the official record (linked on each study). We changed the data's format and added derived fields, including AI-generated summaries, which are labeled as such; the site's Data processing page lists every change. Contact details from the records are not stored.

Provided without warranty; not medical advice. Not affiliated with or endorsed by NLM or NIH.

## License

The code is released under the [MIT License](LICENSE). The MIT license covers the code, not ClinicalTrials.gov data.
