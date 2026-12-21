"""``python -m pipeline build``: write the website's data files from raw records and LLM results.

Outputs (in ``data/processed/``, copied to ``web/public/data/``):
  index.json          one row per cached study, for the list, filters and search
  aggregates.json     counts over all SCLC studies, for the overview chart
  studies/{NCT}.json  one full record per cached study, with enrichment and related links
  schema/*.json       JSON Schemas of the above
"""

from __future__ import annotations

import argparse
import collections
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from pipeline.concepts import ConceptList, load_concepts, load_variants
from pipeline.criteria import split_criteria
from pipeline.display import merge_duplicates, from_v1, from_v2, link_all
from pipeline.drugs import load_drug_codes
from pipeline.aggregate import (
    bucket_for, enrollment_buckets, histograms, label_aliases, light_universe, related, sponsor_key, study_terms,
    term_study_counts,
)
from pipeline.models import (
    Aggregates, AiEligibility, AiSummary, AiTag, AiTags, ConceptsFile, ConceptSummary, Criterion, CriterionV2, DisplayCriterion,
    Enrichment, IndexLimit,
    IndexFile, IndexRow, ProcessedStudy, Provenance, Study, Term, TermsFile, TermSummary, export_schemas,
)
from pipeline.normalize import normalize
from pipeline.tags import Taxonomy, implied_tags, load_taxonomy

RAW = Path("data/raw/ctgov")
CACHE = Path("data/llm-cache")
OUT = Path("data/processed")
WEB = Path("web/public/data")
# Only results that passed or were flagged for review are shown; failed and refused ones are not.
SHOWN = {"passed", "flagged"}


def _cached(task: str, nct: str, cache: Path) -> dict | None:
    path = cache / task / f"{nct}.json"
    if not path.exists():
        return None
    record = json.loads(path.read_text())
    return record if record["provenance"]["validation_status"] in SHOWN else None


_VOCAB: tuple | None = None


def _vocab() -> tuple:
    """Concept list, seen variants and drug codes, loaded once per build."""
    global _VOCAB
    if _VOCAB is None:
        _VOCAB = (load_concepts(), load_variants(), load_drug_codes())
    return _VOCAB


def load_enrichment(nct: str, taxonomy: Taxonomy, cache: Path = CACHE, study: Study | None = None) -> Enrichment | None:
    enrichment = Enrichment()
    if (s := _cached("summary", nct, cache)) is not None:
        judge = _cached("judge", nct, cache)
        status = "flagged" if judge is None or "flagged" in (s["provenance"]["validation_status"], judge["provenance"]["validation_status"]) else "passed"
        enrichment.summary = AiSummary(
            text=s["output"]["summary"], status=status, provenance=Provenance(**s["provenance"]),
            judge_faithful=judge["output"]["faithful"] if judge else None,
            judge_notes=(judge["output"]["notes"] or None) if judge else None,
        )
    split = split_criteria(study.eligibility.criteria_text) if study else []
    text_of = {l.index: l.text for l in split}
    v3 = _cached("eligibility_v3", nct, cache) if study else None  # v3 names lines, so it needs the study's text
    v2 = v3 or _cached("eligibility_v2", nct, cache)
    if (e := v2 or _cached("eligibility", nct, cache)) is not None:
        if v3:
            shown = [from_v2(CriterionV2(**c, source_text=text_of.get(c["line"], ""))) for c in e["output"]["criteria"]]
        elif v2:
            shown = [from_v2(CriterionV2(**c)) for c in e["output"]["criteria"]]
        else:
            shown = [from_v1(Criterion(**c)) for c in e["output"]["criteria"]]
        cohort_of = {l.index: l.cohort for l in split if l.cohort}
        enrichment.eligibility = AiEligibility(
            version="v2" if v2 else "v1",
            criteria=merge_duplicates(link_all(shown, *_vocab()), cohort_of),
            unsectioned_lines=[l.index for l in split if l.section == "unsectioned"],
            status=e["provenance"]["validation_status"], provenance=Provenance(**e["provenance"]),
            cohort_count=len(set(cohort_of.values())),
        )
    if (t := _cached("tagging", nct, cache)) is not None:
        by_id = taxonomy.by_id()
        enrichment.tags = AiTags(
            tags=[AiTag(id=a["tag_id"], label=by_id[a["tag_id"]].label, type=by_id[a["tag_id"]].type,
                        evidence_text=a["evidence_text"]) for a in t["output"]["tags"] if a["tag_id"] in by_id],
            status=t["provenance"]["validation_status"], provenance=Provenance(**t["provenance"]),
        )
    if enrichment.tags is not None and study is not None:
        have = {t.id for t in enrichment.tags.tags}
        by_id = taxonomy.by_id()
        enrichment.tags.tags += [AiTag(id=tid, label=by_id[tid].label, type=by_id[tid].type, evidence_text=drug,
                                       source="treatment")
                                 for tid, drug in implied_tags(study.interventions, taxonomy) if tid not in have]
    if enrichment.summary is None and enrichment.eligibility is None and enrichment.tags is None:
        return None
    return enrichment


def cached_ids(raw: Path) -> list[str]:
    """The stratified sample from the manifest, then any studies added by hand in ``added.json``."""
    ids = json.loads((raw / "manifest.json").read_text())["cached_ids"]
    added = raw / "added.json"
    extra = json.loads(added.read_text())["ids"] if added.exists() else []
    return list(dict.fromkeys([*ids, *extra]))


def concept_summaries(concepts: ConceptList, used: dict[str, set[str]]) -> list[ConceptSummary]:
    """The site's concept list: every concept not deprecated, with its synonyms and how many studies link to it."""
    return [ConceptSummary(id=c.id, label=c.label, definition=c.definition, types=list(c.types), synonyms=list(c.synonyms),
                           study_count=len(used.get(c.id, ()))) for c in concepts.concepts if c.status != "deprecated"]


def index_limits(criteria: list[DisplayCriterion]) -> list[IndexLimit]:
    """Distinct numeric requirements to join, one per linked concept."""
    seen = {(cid, c.operator, c.value, c.unit) for c in criteria
            if c.effect == "required" and c.operator and c.value is not None for cid in c.concept_ids}
    return [IndexLimit(concept_id=cid, operator=op, value=v, unit=u) for cid, op, v, u in sorted(seen, key=repr)]


def index_row(study: Study, enrichment: Enrichment | None, bucket: str | None, terms: list[str] | None = None,
              in_universe: bool = True) -> IndexRow:
    return IndexRow(
        in_universe=in_universe,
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
        sponsor_key=sponsor_key(study.lead_sponsor.name if study.lead_sponsor else None),
        terms=terms or [],
        conditions=study.conditions,
        tags=[t.id for t in enrichment.tags.tags] if enrichment and enrichment.tags else [],
        concepts=sorted({i for c in enrichment.eligibility.criteria for i in c.concept_ids})
        if enrichment and enrichment.eligibility else [],
        enriched=enrichment is not None,
        phases=[p for p in study.phase.phases if p != "NA"],
        limits=index_limits(enrichment.eligibility.criteria) if enrichment and enrichment.eligibility else [],
    )


def _with_evidence(terms: list[Term], enrichment: Enrichment | None) -> list[Term]:
    """Tag rows carry the quote their AI tag rests on; tags implied by a listed treatment say so instead."""
    tags = enrichment.tags.tags if enrichment and enrichment.tags else []
    by_key = {f"tag:{t.id}": t for t in tags}
    by_label = {t.label.lower(): t for t in tags}
    for t in terms:
        if "tag" in t.sources and (tag := by_key.get(t.key) or by_label.get(t.label.lower())):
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
    enrichments = {s.nct_id: load_enrichment(s.nct_id, taxonomy, cache, s) for s in studies}
    tags = {n: [t.id for t in e.tags.tags] for n, e in enrichments.items() if e and e.tags}
    criteria = {n: e.eligibility.criteria for n, e in enrichments.items() if e and e.eligibility}

    light = light_universe(universe)
    buckets = enrollment_buckets([r["enrollment"] for r in light if r["enrollment"] is not None])
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if out.exists():
        shutil.rmtree(out)
    (out / "studies").mkdir(parents=True)
    tag_labels = {t.id: t.label for t in taxonomy.tags}
    drugs = _vocab()[2]
    aliases = label_aliases(studies, tag_labels)
    counts = term_study_counts(studies, tags, tag_labels, drugs, aliases)
    sponsors = collections.Counter(sponsor_key(s.lead_sponsor.name if s.lead_sponsor else None) for s in studies)
    rows = []
    summaries: dict[str, TermSummary] = {}
    for s in studies:
        e = enrichments[s.nct_id]
        bucket = bucket_for(s.enrollment.count, buckets)
        terms = _with_evidence(study_terms(s, tags.get(s.nct_id, []), tag_labels, drugs, aliases, counts), e)
        skey = sponsor_key(s.lead_sponsor.name if s.lead_sponsor else None)
        processed = ProcessedStudy(
            study=s, enrichment=e, terms=terms,
            related=related(s, studies, tags, criteria, tag_labels=tag_labels, drugs=drugs, aliases=aliases),
            enrollment_bucket=bucket, sponsor_study_count=sponsors[skey] if skey else 0,
            in_universe=s.nct_id in universe_ids,
        )
        (out / "studies" / f"{s.nct_id}.json").write_text(processed.model_dump_json(indent=1) + "\n")
        rows.append(index_row(s, e, bucket, [t.key for t in terms], in_universe=s.nct_id in universe_ids))
        for t in terms:
            summaries.setdefault(t.key, TermSummary(key=t.key, label=t.label, kind=t.kind, study_count=len(counts[t.key])))

    index = IndexFile(generated_at=now, data_timestamp=manifest.get("dataTimestamp"),
                      taxonomy_version=taxonomy.version, studies=rows)
    (out / "index.json").write_text(index.model_dump_json() + "\n")

    hist = histograms(light)
    aggregates = Aggregates(
        generated_at=now, data_timestamp=manifest.get("dataTimestamp"), cached_count=len(studies),
        enriched_count=sum(1 for e in enrichments.values() if e), enrollment_buckets=buckets, **hist,
    )
    (out / "aggregates.json").write_text(aggregates.model_dump_json(indent=1) + "\n")
    (out / "taxonomy.json").write_text(json.dumps(taxonomy.model_dump(), indent=1) + "\n")
    concepts = load_concepts()
    used: dict[str, set[str]] = {}
    for row in rows:
        for cid in row.concepts:
            used.setdefault(cid, set()).add(row.nct_id)
    concepts_file = ConceptsFile(version=concepts.version, concepts=concept_summaries(concepts, used))
    (out / "concepts.json").write_text(concepts_file.model_dump_json() + "\n")
    terms_file = TermsFile(terms=sorted(summaries.values(), key=lambda t: t.key))
    (out / "terms.json").write_text(terms_file.model_dump_json() + "\n")
    export_schemas(out / "schema")

    if web is not None:
        if web.exists():
            shutil.rmtree(web)
        shutil.copytree(out, web)
    return {"studies": len(studies), "enriched": aggregates.enriched_count, "universe": len(light)}


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--no-web", action="store_true", help="don't copy the output into web/public/data/")


def run(args: argparse.Namespace) -> int:
    stats = run_build(web=None if args.no_web else WEB)
    print(f"built {stats['studies']} studies ({stats['enriched']} enriched), aggregates over {stats['universe']}")
    return 0
