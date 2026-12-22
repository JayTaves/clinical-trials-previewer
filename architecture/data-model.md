# How the data is organized

The site has no server and no database. A Python pipeline turns registry records into JSON files, and the browser downloads only the files a page needs. This page explains those files: what each one holds, how they link to each other, why they're JSON, and what happens to missing or unusual data.

## Three layers, one direction

Data moves through three layers. Each layer is built only from the layer before it and from hand-reviewed config, so a build is repeatable and needs no network.

```mermaid
flowchart LR
  CTG[ClinicalTrials.gov API] -->|fetch| RAW[(1. Raw records<br/>data/raw/ctgov)]
  RAW -->|enrich| CACHE[(2. AI results<br/>data/llm-cache)]
  CONFIG[(Reviewed config<br/>pipeline/config)] --> CACHE
  RAW -->|build| OUT[(3. Site files<br/>data/processed)]
  CACHE -->|build| OUT
  CONFIG -->|build| OUT
  OUT --> SITE[Static site]
```

| Layer | Folder | Written by | Changes when | Committed |
|---|---|---|---|---|
| 1. Raw records | `data/raw/ctgov/` (30 MB) | `pipeline fetch` | A study is added or updated in the registry | Yes |
| 2. AI results | `data/llm-cache/<task>/<NCT>.json` (8 MB) | `pipeline enrich` | A study's input text, a prompt or a model changes | Yes |
| Reviewed config | `pipeline/config/` | People, through pull requests | Someone edits the tag list, concept list, units or drug codes | Yes |
| 3. Site files | `data/processed/` (40 MB), copied to `web/public/data/` | `pipeline build` | Any of the above changes | No: CI rebuilds them on every push |

Raw records and AI results are committed so that a build never calls ClinicalTrials.gov or Claude. CI stays fast and free, and every change to the data shows up as a reviewable diff. In production the same layout moves from git to S3 (see [the production plan](README.md#13-what-changes-from-the-poc)).

## Layer 1: raw records

- **`universe.json`** lists every study whose conditions map to the MeSH term "Small Cell Lung Carcinoma": 1,218 studies, with a few fields each (ID, title, phase, status, start date). Overview counts are taken over this set.
- **`studies/<NCT>.json`** is the full record for each study, as the API returned it, minus contact details. Contacts, officials, investigator names and email addresses in free text are removed before anything is written (`pipeline/privacy.py`). The registry's results section is dropped too.
- **`added.json`** lists 41 studies added by hand. 20 of them are already in the set. The other 21 are studies of other cancers that test a treatment also studied in small cell lung cancer.
- **`manifest.json`** records the run: the API version, the registry's own `dataTimestamp`, the filter used, and which records are cached.

A fetch downloads everything before it writes anything, so a failed fetch leaves the previous data as it was.

## Layer 2: AI results

There is one file per task per study, for example `data/llm-cache/summary/NCT04155034.json`. Each file holds the model's output and its provenance:

| Field | What it is |
|---|---|
| `model` | The model that wrote the output, or "Claude Code session, no API" for runs done in a development session |
| `prompt_version` | Which prompt produced it, such as `setting_v1` |
| `input_hash` | A sha256 of the system prompt, the input, the prompt version, the model and the output schema |
| `generated_at` | When it was written |
| `validation_status` | `passed`, `flagged` (shown with a note), `failed` or `refused` (kept out of the site) |

The input hash is the cache key. A study is sent to the model again only when one of those five things changes, so a re-run costs nothing for unchanged studies.

| Task | What it produces | Studies |
|---|---|---|
| `summary` and `judge` | A one-sentence plain-English summary, and a second model's check that it is faithful to the record | 71 |
| `eligibility_v2`, `eligibility_v3` | Each inclusion and exclusion line as a structured criterion: type, concept, numeric limit, unit, time window | 71 |
| `tagging` | Topic tags from the reviewed tag list, each with the quote it rests on | 71 |
| `setting` | Stage and line of treatment, each with a quote from the record | All 1,218 |

**Two eligibility versions sit side by side.** v3 is the cheaper format: each criterion names its line number instead of quoting the line. The build reads the newest version that passed for each study, so 4 studies show v3 and 67 show v2. The next paid run moves every study to v3, and the v2 files can then be deleted.

## Reviewed config

These files are the vocabularies the AI and the build must use. People change them through pull requests, guided by the review report (`pipeline review`).

| File | What it holds |
|---|---|
| `taxonomy.yaml` | The tag list (version 2): each tag's ID, label, type, definition and, for drug-class tags, the drugs it covers |
| `concepts.yaml` | Canonical eligibility concepts, so "ECOG 0–1" and "performance status ≤1" group together (a draft, under review) |
| `units.yaml` | The closed list of units a numeric limit may use |
| `drug_codes.json` | Every drug name in the cached studies, looked up in RxNorm and the NCI Thesaurus: 1,834 names, 1,167 of them resolved, with WHO (ATC) classes where they exist |

## Layer 3: site files

The build writes one small index for the study list and one file per study for the study page. A page never downloads more than it shows.

| File | Size | Holds | Read by |
|---|---|---|---|
| `index.json` | 1.5 MB | One row per study: everything the list, its filters, search and the Overview charts need (title, summary, phase, status, size, sponsor, topics, concepts, numeric limits, stage, line, drug classes, start year) | Study list, search, Overview |
| `studies/<NCT>.json` | 37 MB in all | The full study: the cleaned registry record, its AI results, its topics, related studies and derived fields | Study page |
| `aggregates.json` | 7 KB | Counts over the whole set: phase by status, start years, size buckets | Every page |
| `terms.json` | 400 KB | Every topic and drug key with its label and study count | Search suggestions on the study list |
| `concepts.json` | 47 KB | The concept list with how many studies use each concept | Study list (requirement filter), study page (eligibility) |
| `taxonomy.json` | 19 KB | The tag list with each tag's definition | Data processing page |
| `condition_tree.json` | 1.2 MB | Where small cell lung cancer sits among related conditions, with trial counts | Condition tree |
| `schema/all.schema.json` | | JSON Schema for every file above | Type generation, tests |

**One definition of every count.** The Overview charts and the study list filter the same `index.json` rows with the same function (`web/src/data/overview.ts`), and a test checks every chart segment against the length of the list it links to. A number on a chart is always the number of studies you get when you click it.

**Types come from the data model.** `pipeline/models.py` defines every file's shape in Pydantic. The build writes JSON Schema from those models, and the site's TypeScript types are generated from the schema (`npm run gen:types`). CI fails if the committed types drift from the models.

**Derived fields say where they come from.** Fields the build computes, such as a study's size bucket or the number of studies sharing a topic, carry a description in the schema. The site's notes on how each figure was made are kept in step with those descriptions by a test (`web/src/data/derivedFields.ts`).

## How records link

Every link between files is an ID or a key, never a copied record.

| Key | Example | Links |
|---|---|---|
| NCT ID | `NCT04155034` | A study everywhere: raw record, AI results, site file, list row |
| Topic key | `mesh:D008175` (Lung Neoplasms), `tag:dll3`, `kw:recurrent small cell lung cancer` | A study's topics to the filtered list and to other studies with the same topic |
| Drug key | `drug:ncit:C491` (etoposide), `drug:rxcui:1719767`, `drug:name:zg006` | A drug, by its NCI code where it has one, else its RxNorm ID, else its name. NCI files a drug's generic, brand and code names under one code, so they link together. |
| Concept ID | `performance_status` | Eligibility criteria about the same thing, across studies |
| Tag ID | `extensive_stage` | AI tags to their definition in the tag list |

## Missing and unusual data

The rule is to show a gap as a gap: missing values are counted and labeled, never dropped or guessed.

| Case | How often | What the site does |
|---|---|---|
| No phase | 247 studies (observational, not phased, expanded access) | Shown as "Observational", "Not phased" or "Expanded access", and filterable |
| No enrollment count | 40 studies | No size bucket; the study page shows "Size not stated" |
| No start date | 13 studies | Counted as "Start year not stated" under the history chart |
| Stage or line not stated | 212 and 164 studies | Their own chart segments, "Stage not stated" and "Line not stated", linking to those studies |
| Not a treatment study (screening, biomarkers, supportive care) | 133 studies | Its own stage segment, "Not a treatment study" |
| Criteria without "Inclusion" and "Exclusion" headings (common in older records) | | The lines are marked "unsectioned"; the AI decides which list each belongs in, and the study page says so |
| Studies of other cancers | 21 studies | Labeled "Not small cell lung cancer" and left out of every overview count |
| A study that isn't cached | | Fetched live from ClinicalTrials.gov when opened, cleaned the same way in the browser, and shown without AI fields |
| AI output that failed its checks | | Kept in the cache for review, never shown |
| AI output that passed with a concern | | Shown, with the concern noted |
| Withdrawn studies | | Skipped when fetching |

## Why JSON files and not a database

- **Nothing runs when a page loads.** Every page reads precomputed files from a CDN, so there is no server to secure, scale or keep up.
- **The data set is small enough.** 1,239 studies fit in a 1.5 MB index that the browser filters instantly.
- **Changes are reviewable.** Each study is its own file, so a pull request shows exactly which records and AI results changed.
- **Production keeps the same shape.** The full registry (617,096 studies) needs the index split into shards and search on OpenSearch, but study files, cache keys and provenance stay the same. See [the production plan](README.md#15-path-to-scale).
