### The Project

I chose to focus on Clinical Trials data by expanding and improving on the data already available on clinicaltrials.gov. The government data is already extensive and helpful so I wanted to expand on it and let it shine without changing too much. My main area of focus was quickly comparing the inclusion and exclusion criteria of trials. Comparing trial results side-by-side isn't a typical workflow because the inclusion criteria and different methodologies can lead to drastically different results. Comparing the criteria themselves is often done however, to understand the current work and inform future studies.

I created an LLM tagging and summarization pipeline that will enrich current clinical trials data with
- Study summaries that are easily understandable at a glance
- Auto-categorization of inclusion/exclusion data for quick comparison to other similar trials

### Scope of data

I picked Small-Cell Lung Cancer as a subset to focus on for this project. Out of 617,096 clinical trials in total there were 1,218 in the SCLC subset. The site holds all of them. Every one has its stage and line of treatment read by AI, and 71 went through my full LLM pipeline: summary, structured eligibility and tags. Based on the cost to process the first 25 of those I anticipate that processing the full set of data would cost [about $81,000 on demand, or about $41,000 with batch pricing](architecture/README.md#10-cost-estimate-per-month-rough) and processing only recent data (479,617 studies first posted in 2013 or later) would be [about $63,000 on demand, or about $32,000 with batch pricing](architecture/README.md#10-cost-estimate-per-month-rough). Daily processing based on current volume would cost [about $48 a weekday](architecture/README.md#10-cost-estimate-per-month-rough), and at most about $130 if every updated study's text changed.

I'm sure there are many good test subsets, but SCLC seemed to have rich data and importantly had enough medical and scientific jargon that I as a reviewer benefitted from the tags and the summaries so I could get a sense of how helpful they were. 

### Screenshots

![Overview chart: small cell lung cancer trials split by stage and line of treatment; selecting a part shows what those trials test and links to exactly those studies](screenshots/5-overview-chart.png)

![Study page: AI summary, drug links, topics with AI and rule-based tags, and study size against the registry](screenshots/1-study-page.png)

![Eligibility: criteria structured by Claude, merged duplicates, standard units and shared requirement names](screenshots/2-eligibility.png)

![Study search: suggestions built in the browser, synonym matching and search by numeric limit](screenshots/3-search.png)

![Related studies sorted into earlier and further along, with a reason for each link, and links to other registries](screenshots/4-related-studies.png)

### Current Architecture

![Current proof-of-concept flow: a local Python pipeline writes data files that GitHub Actions builds into the static site on GitHub Pages](architecture/current.png)

### Proposed Production Architecture

![Proposed AWS production architecture: scheduled ingest, Bedrock enrichment, review, build and publish to S3 behind CloudFront](architecture/production.png)

### Design Choices

- **Static files, no server.** A Python pipeline turns registry records into JSON, and the browser downloads only what a page shows: a 1.5 MB index for the list and the charts, and one file per study. Nothing is computed when a page loads, and nothing needs securing or scaling. [How the data is organized](architecture/data-model.md) walks through every file.
- **Three layers, built in one direction.** Raw records, AI results and the site files are separate folders. The first two are committed, so a build never calls ClinicalTrials.gov or Claude, CI is free, and every data change is a reviewable diff.
- **AI output is cached by its input.** Each result is keyed by a hash of the prompt, input, model and schema, so re-runs only pay for what changed. Each result also records which model and prompt wrote it and whether it passed its checks. Failed output never reaches the site.
- **AI quotes its evidence, and code checks the quote.** Tags, stage and line of treatment each come with a quote from the record, and the pipeline rejects any quote that isn't really there. Summaries get a second model's faithfulness check.
- **Standard vocabularies over free text.** Conditions use the registry's MeSH terms, drugs are keyed to RxNorm and NCI Thesaurus codes, and eligibility criteria must use a closed list of units and a shared list of concepts. That's what lets "ECOG ≤ 1" in one trial match "performance status 0–1" in another.
- **Gaps are shown, not hidden.** Missing phases, sizes and start years, unstated stages and studies that aren't about treatment all get their own labeled bucket, and every chart number links to exactly the studies it counts.
- **Rules where rules work.** Drug classes come from drug codes and drug-name stems, not AI, and search runs in the browser with synonym matching.

### Technical Setup instructions

The live site is at https://jaytaves.github.io/clinical-trials-previewer/.

- `pipeline/`: an offline Python pipeline that fetches records from the ClinicalTrials.gov API, normalizes them, adds LLM-generated summaries, structured eligibility criteria and tags, and writes JSON files for the site.
- `web/`: the static React site (Vite + TypeScript), served from GitHub Pages.

**Requirements:** [uv](https://docs.astral.sh/uv/) (it installs Python 3.12) and Node 22 or later. On macOS:

```bash
brew install uv node
```

**Build the data and run the site locally:**

```bash
uv run python -m pipeline build
(cd web && npm install && npm run dev)
```

The raw records (`data/raw/ctgov/`) and the AI results (`data/llm-cache/`) are committed, so `build` needs no network and no API key. It writes `data/processed/` and copies it into `web/public/data/`.

**Run the tests** (the web tests read `data/processed/`, so run `build` first):

```bash
uv run pytest
(cd web && npm test)
```

**Deploy:** pushing to `main` runs the tests, builds the data and the site, and deploys to GitHub Pages (`.github/workflows/pages.yml`). In the repository's Pages settings, Source must be set to "GitHub Actions".

**Refresh the data and re-run the AI enrichment:**

```bash
uv run python -m pipeline fetch              # cache any new study in the set from ClinicalTrials.gov
uv run python -m pipeline conditions         # recount every registered trial for the condition tree (about 15 minutes)
uv run python -m pipeline enrich --dry-run   # cost estimate; makes no calls
uv run python -m pipeline enrich             # Claude API: summaries, eligibility, tags for pipeline/config/enrich_sample.txt
uv run python -m pipeline review             # Markdown report of flags, fit issues and proposed tags
```

Enrichment calls the Claude API and is billed to your Claude Console account. Sign in with `ant auth login`, or set `ANTHROPIC_API_KEY`. Results are cached by a hash of their input, so unchanged studies aren't sent again. After changing `pipeline/models.py`, run `build` and then `npm run gen:types` in `web/` to regenerate the TypeScript types.

**Re-render the architecture diagrams** (needs Graphviz: `brew install graphviz`):

```bash
uv run --group diagrams python architecture/diagrams/current.py
uv run --group diagrams python architecture/diagrams/production.py
```
