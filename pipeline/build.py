"""``python -m pipeline build``: write the website's data files from raw records and LLM results.

Outputs (in ``data/processed/``, copied to ``web/public/data/``):
  index.json          one row per cached study, for the list, filters and search
  aggregates.json     counts over all SCLC studies, for the overview chart
  studies/{NCT}.json  one full record per cached study, with enrichment and related links
  taxonomy.json       the tag list
  concepts.json       the eligibility concept list, with how many studies link to each
  terms.json          every topic and drug key, with its label and study count
  condition_tree.json every registered trial, counted at each level of the MeSH condition tree
  schema/             the JSON Schema of all of these, for the web app's types (not copied to the site)
"""

from __future__ import annotations

import argparse
import collections
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from pipeline.concepts import ConceptList
from pipeline.conditions import FILE_NAME as CONDITION_TREE, load_tree
from pipeline.criteria import split_criteria
from pipeline.display import Vocab, from_v2, link_all, merge_duplicates
from pipeline.drugs import norm
from pipeline.fetch import cached_ids
from pipeline.aggregate import (
    Corpus, bucket_for, enrollment_buckets, histograms, label_aliases, lead_sponsor_key, light_universe, related,
)
from pipeline.models import (
    Aggregates, AiEligibility, AiSummary, AiTag, AiTags, ConceptsFile, ConceptSummary, CriterionV2, DisplayCriterion,
    DrugClass, Enrichment, IndexLimit, Setting,
    IndexFile, IndexRow, ProcessedStudy, Provenance, Study, Term, TermsFile, TermSummary, export_schemas,
)
from pipeline.llm import read_eligibility, read_result
from pipeline.normalize import normalize
from pipeline.drug_classes import drug_classes
from pipeline.tags import Taxonomy, implied_tags, load_taxonomy
from pipeline.tasks.setting import SETTING_TAG_IDS, SettingOut, setting_tags

RAW = Path("data/raw/ctgov")
CACHE = Path("data/llm-cache")
OUT = Path("data/processed")
WEB = Path("web/public/data")
# Only results that passed or were flagged for review are shown; failed and refused ones are not.
SHOWN = {"passed", "flagged"}
# A key's kind across studies: a keyword or tag that matches a MeSH term joins it as a condition.
KIND_OF_KEY = {"mesh": "condition", "tag": "tag", "kw": "keyword", "drug": "drug"}


def _cached(task: str, nct: str, cache: Path) -> dict | None:
    record = read_result(cache, task, nct)
    return record if record and record["provenance"]["validation_status"] in SHOWN else None


def load_enrichment(study: Study, taxonomy: Taxonomy, vocab: Vocab, cache: Path = CACHE) -> Enrichment | None:
    nct, by_id = study.nct_id, taxonomy.by_id()
    enrichment = Enrichment()
    if (s := _cached("summary", nct, cache)) is not None:
        judge = _cached("judge", nct, cache)
        status = "flagged" if judge is None or "flagged" in (s["provenance"]["validation_status"], judge["provenance"]["validation_status"]) else "passed"
        enrichment.summary = AiSummary(
            text=s["output"]["summary"], status=status, provenance=Provenance(**s["provenance"]),
            judge_faithful=judge["output"]["faithful"] if judge else None,
            judge_notes=(judge["output"]["notes"] or None) if judge else None,
        )
    split = split_criteria(study.eligibility.criteria_text)
    text_of = {l.index: l.text for l in split}
    if (found := read_eligibility(cache, nct, SHOWN)) is not None:
        task, e = found
        if task == "eligibility_v3":  # v3 names its line: fill in that line's text, and drop lines that no longer exist
            shown = [from_v2(CriterionV2(**c, source_text=text_of[c["line"]]))
                     for c in e["output"]["criteria"] if c["line"] in text_of]
        else:
            shown = [from_v2(CriterionV2(**c)) for c in e["output"]["criteria"]]
        cohort_of = {l.index: l.cohort for l in split if l.cohort}
        enrichment.eligibility = AiEligibility(
            criteria=merge_duplicates(link_all(shown, *vocab), cohort_of),
            unsectioned_lines=[l.index for l in split if l.section == "unsectioned"],
            status=e["provenance"]["validation_status"], provenance=Provenance(**e["provenance"]),
            cohort_count=len(set(cohort_of.values())),
        )
    def tag(tid: str, evidence: str, source: str = "ai") -> AiTag:
        return AiTag(id=tid, label=by_id[tid].label, type=by_id[tid].type, evidence_text=evidence, source=source)

    # Stage and line come from the setting task alone: the tagging task's copies of those tags are dropped.
    st = _cached("setting", nct, cache)
    setting_out = SettingOut(**st["output"]) if st else None
    if st is not None:
        enrichment.setting = Setting(**setting_out.model_dump(exclude={"fit_issues"}),
                                     status=st["provenance"]["validation_status"], provenance=Provenance(**st["provenance"]))
    from_setting = [tag(tid, ev) for tid, ev in setting_tags(setting_out) if tid in by_id] if setting_out else []
    t = _cached("tagging", nct, cache)
    if t is not None:
        tags = [tag(a["tag_id"], a["evidence_text"]) for a in t["output"]["tags"]
                if a["tag_id"] in by_id and (st is None or a["tag_id"] not in SETTING_TAG_IDS)]
        tags += [x for x in from_setting if x.id not in {y.id for y in tags}]
        have = {x.id for x in tags}
        tags += [tag(tid, drug, "treatment") for tid, drug in implied_tags(study.interventions, taxonomy) if tid not in have]
        enrichment.tags = AiTags(tags=tags, status=t["provenance"]["validation_status"], provenance=Provenance(**t["provenance"]))
    elif from_setting:
        enrichment.tags = AiTags(tags=from_setting, status=st["provenance"]["validation_status"],
                                 provenance=Provenance(**st["provenance"]))
    if enrichment.summary is None and enrichment.eligibility is None and enrichment.tags is None \
            and enrichment.setting is None:
        return None
    return enrichment


def concept_summaries(concepts: ConceptList, used: dict[str, set[str]]) -> list[ConceptSummary]:
    """The site's concept list: every concept not deprecated, with its synonyms and how many studies link to it."""
    return [ConceptSummary(id=c.id, label=c.label, definition=c.definition, types=list(c.types), synonyms=list(c.synonyms),
                           study_count=len(used.get(c.id, ()))) for c in concepts.concepts if c.status != "deprecated"]


def index_limits(criteria: list[DisplayCriterion]) -> list[IndexLimit]:
    """Distinct numeric requirements to join: one per concept, operator, value and unit."""
    seen = {(cid, c.operator, c.value, c.unit) for c in criteria
            if c.effect == "required" and c.operator and c.value is not None for cid in c.concept_ids}
    return [IndexLimit(concept_id=cid, operator=op, value=v, unit=u) for cid, op, v, u in sorted(seen, key=repr)]


def _lines(setting: Setting | None) -> list[str]:
    if setting is None or setting.line in ("not_stated", "not_applicable"):
        return []
    return list(setting.lines) if setting.line == "more_than_one" else [setting.line]


def index_row(study: Study, enrichment: Enrichment | None, bucket: str | None, terms: list[str] | None = None,
              in_universe: bool = True, drug_classes: list[DrugClass] | None = None) -> IndexRow:
    setting = enrichment.setting if enrichment else None
    start = study.dates.start.value if study.dates.start else None
    return IndexRow(
        in_universe=in_universe,
        stage=setting.stage if setting else "not_stated",
        line=setting.line if setting else "not_stated",
        lines=_lines(setting),
        drug_classes=drug_classes or ["none"],
        start_year=int(start[:4]) if start else None,
        nct_id=study.nct_id,
        title=study.brief_title,
        summary=enrichment.summary.text if enrichment and enrichment.summary else None,
        study_type=study.study_type,
        phase_label=study.phase.label,
        phase_rank=study.phase.rank,
        status=study.status.overall,
        status_label=study.status.label,
        status_group=study.status.group,
        enrollment_count=study.enrollment.count,
        enrollment_type=study.enrollment.type,
        enrollment_bucket=bucket,
        start=study.dates.start.value if study.dates.start else None,
        sponsor=study.lead_sponsor.name if study.lead_sponsor else None,
        sponsor_key=lead_sponsor_key(study),
        terms=terms or [],
        conditions=study.conditions,
        tags=[t.id for t in enrichment.tags.tags] if enrichment and enrichment.tags else [],
        concepts=sorted({i for c in enrichment.eligibility.criteria for i in c.concept_ids})
        if enrichment and enrichment.eligibility else [],
        enriched=enrichment is not None and (enrichment.summary is not None or enrichment.eligibility is not None),
        phases=[p for p in study.phase.phases if p != "NA"],
        limits=index_limits(enrichment.eligibility.criteria) if enrichment and enrichment.eligibility else [],
    )


def _with_evidence(terms: list[Term], enrichment: Enrichment | None) -> list[Term]:
    """Tag rows carry the quote their AI tag rests on; tags implied by a listed treatment say so instead."""
    tags = enrichment.tags.tags if enrichment and enrichment.tags else []
    by_key = {f"tag:{t.id}": t for t in tags}
    by_label = {norm(t.label): t for t in tags}  # a tag that joined a MeSH term's row, as label_aliases matched it
    for t in terms:
        if "tag" in t.sources and (tag := by_key.get(t.key) or by_label.get(norm(t.label))):
            t.evidence = tag.evidence_text
            if tag.source == "treatment":
                t.sources = ["treatment" if s == "tag" else s for s in t.sources]
    return terms


def run_build(raw: Path = RAW, cache: Path = CACHE, out: Path = OUT, web: Path | None = WEB) -> dict:
    manifest = json.loads((raw / "manifest.json").read_text())
    universe = json.loads((raw / "universe.json").read_text())["studies"]
    taxonomy = load_taxonomy()
    studies = [normalize(json.loads((raw / "studies" / f"{nct}.json").read_text())) for nct in cached_ids(raw)]
    universe_ids = {r["protocolSection"]["identificationModule"]["nctId"] for r in universe}
    vocab = Vocab.load()
    enrichments = {s.nct_id: load_enrichment(s, taxonomy, vocab, cache) for s in studies}
    tags = {n: [t.id for t in e.tags.tags] for n, e in enrichments.items() if e and e.tags}
    criteria = {n: e.eligibility.criteria for n, e in enrichments.items() if e and e.eligibility}

    light = light_universe(universe)
    buckets = enrollment_buckets([r["enrollment"] for r in light if r["enrollment"] is not None])
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if out.exists():
        shutil.rmtree(out)
    (out / "studies").mkdir(parents=True)
    tag_labels = {t.id: t.label for t in taxonomy.tags}
    corpus = Corpus.build(studies, tags, criteria, tag_labels, vocab.drugs, label_aliases(studies, tag_labels))
    sponsors = collections.Counter(lead_sponsor_key(s) for s in studies)
    rows = []
    summaries: dict[str, TermSummary] = {}
    for s in studies:
        e = enrichments[s.nct_id]
        bucket = bucket_for(s.enrollment.count, buckets)
        terms = _with_evidence(corpus.terms[s.nct_id], e)
        skey = lead_sponsor_key(s)
        classes = drug_classes(s, vocab.drugs, taxonomy)
        processed = ProcessedStudy(
            drug_classes=classes,
            study=s, enrichment=e, terms=terms, related=related(s, corpus),
            enrollment_bucket=bucket, sponsor_study_count=sponsors[skey] if skey else 0,
            in_universe=s.nct_id in universe_ids,
        )
        (out / "studies" / f"{s.nct_id}.json").write_text(processed.model_dump_json(indent=1) + "\n")
        rows.append(index_row(s, e, bucket, [t.key for t in terms], in_universe=s.nct_id in universe_ids,
                              drug_classes=classes))
        for t in terms:
            summaries.setdefault(t.key, TermSummary(key=t.key, label=t.label, kind=KIND_OF_KEY[t.key.split(":")[0]],
                                                     study_count=len(corpus.sharing[t.key])))

    index = IndexFile(generated_at=now, data_timestamp=manifest.get("dataTimestamp"),
                      taxonomy_version=taxonomy.version, studies=rows)
    (out / "index.json").write_text(index.model_dump_json() + "\n")

    hist = histograms(light)
    aggregates = Aggregates(
        generated_at=now, data_timestamp=manifest.get("dataTimestamp"), cached_count=len(studies),
        enriched_count=sum(1 for r in rows if r.enriched), enrollment_buckets=buckets, **hist,
    )
    (out / "aggregates.json").write_text(aggregates.model_dump_json(indent=1) + "\n")
    (out / "taxonomy.json").write_text(json.dumps(taxonomy.model_dump(), indent=1) + "\n")
    concepts = vocab.concepts
    used: dict[str, set[str]] = {}
    for row in rows:
        for cid in row.concepts:
            used.setdefault(cid, set()).add(row.nct_id)
    concepts_file = ConceptsFile(version=concepts.version, concepts=concept_summaries(concepts, used))
    (out / "concepts.json").write_text(concepts_file.model_dump_json() + "\n")
    terms_file = TermsFile(terms=sorted(summaries.values(), key=lambda t: t.key))
    (out / "terms.json").write_text(terms_file.model_dump_json() + "\n")
    (out / CONDITION_TREE).write_text(load_tree(raw).model_dump_json() + "\n")
    export_schemas(out / "schema")

    if web is not None:
        if web.exists():
            shutil.rmtree(web)
        shutil.copytree(out, web, ignore=shutil.ignore_patterns("schema"))  # for type generation, not the site
    return {"studies": len(studies), "enriched": aggregates.enriched_count, "universe": len(light)}


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--no-web", action="store_true", help="don't copy the output into web/public/data/")


def run(args: argparse.Namespace) -> int:
    stats = run_build(web=None if args.no_web else WEB)
    print(f"built {stats['studies']} studies ({stats['enriched']} enriched), aggregates over {stats['universe']}")
    return 0
