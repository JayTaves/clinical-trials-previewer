"""Cross-study derived data: chart aggregates, enrollment buckets, related-study links."""

from __future__ import annotations

import collections
from dataclasses import dataclass

from pipeline.drugs import DrugCodes, drug_key, norm
from pipeline.models import DisplayCriterion, EnrollmentBucket, Related, Study, Term
from pipeline.normalize import STATUS_GROUPS, STATUS_ORDER, phase_info

# Every study in the dataset has this condition, so it links nothing.
UNIVERSAL_CONDITIONS = {"Small Cell Lung Carcinoma"}
UNIVERSAL_KEYWORDS = {"small cell lung cancer", "small cell lung carcinoma", "small-cell lung cancer", "sclc"}
DRUG_TYPES = {"DRUG", "BIOLOGICAL"}
# Registered as drug interventions but not a specific drug, so they don't link studies.
NOT_DRUGS = {"chemotherapy", "standard chemotherapy", "supportive care"}
NOT_DRUG_PREFIXES = ("standard of care", "best supportive care")  # e.g. "standard of care endocrine therapy"
# Order of statuses within one phase, from earliest to furthest along.
STATUS_PROGRESS = {"Not yet recruiting": 0, "Recruiting": 1, "Active, not recruiting": 2, "Completed": 3}
PHASE_ORDER = ["Early Phase 1", "Phase 1", "Phase 1/2", "Phase 2", "Phase 2/3", "Phase 3", "Phase 4",
               "Not phased", "Phase not reported", "Observational", "Expanded access"]
SIMILARITY_THRESHOLD = 0.25


def is_specific_drug(name: str) -> bool:
    n = norm(name)
    return "placebo" not in n and n not in NOT_DRUGS and not n.startswith(NOT_DRUG_PREFIXES)


def progress_key(study: Study) -> tuple[int | None, int | None, int]:
    """(phase rank, status progress, enrollment) - None where not comparable."""
    return (
        study.phase.rank,
        STATUS_PROGRESS.get(study.status.group),
        study.enrollment.count or 0,
    )


def direction(me: Study, other: Study) -> str:
    """Where ``other`` sits relative to ``me`` in the development funnel."""
    (rank_a, status_a, size_a), (rank_b, status_b, size_b) = progress_key(me), progress_key(other)
    if rank_a is None or rank_b is None:
        return "other"
    if rank_a != rank_b:
        return "further_along" if rank_b > rank_a else "earlier_stage"
    if status_a is None or status_b is None:
        return "other"
    if status_a != status_b:
        return "further_along" if status_b > status_a else "earlier_stage"
    if size_a == size_b:
        return "other"
    return "further_along" if size_b > size_a else "earlier_stage"


def keyword_key(text: str) -> str:
    return f"kw:{norm(text)}"


def label_aliases(studies: list[Study], tag_labels: dict[str, str]) -> dict[str, str]:
    """Normalized MeSH term and tag labels to their keys, so a matching keyword or tag joins that topic."""
    out: dict[str, str] = {}
    for s in studies:
        for m in s.condition_mesh:
            if m.term not in UNIVERSAL_CONDITIONS:
                out.setdefault(norm(m.term), f"mesh:{m.id}")
    for tag_id, label in tag_labels.items():
        out.setdefault(norm(label), f"tag:{tag_id}")
    return out


def study_terms(study: Study, tag_ids: list[str], tag_labels: dict[str, str], drugs: dict[str, DrugCodes],
                aliases: dict[str, str]) -> list[Term]:
    """The study's topics (condition MeSH terms, AI tags, registry keywords) and drugs, merged by key."""
    rows: dict[str, Term] = {}

    def add(key: str, label: str, kind: str, source: str | None = None, intervention: str | None = None) -> None:
        if key in rows:
            if source and source not in rows[key].sources:
                rows[key].sources.append(source)
            return
        rows[key] = Term(key=key, label=label, kind=kind, sources=[source] if source else [], intervention=intervention)

    universal = UNIVERSAL_KEYWORDS | {norm(t) for t in UNIVERSAL_CONDITIONS}
    for m in study.condition_mesh:
        if m.term not in UNIVERSAL_CONDITIONS:
            add(f"mesh:{m.id}", m.term, "condition", "mesh")
    for t in tag_ids:
        label = tag_labels.get(t, t)
        add(aliases.get(norm(label), f"tag:{t}"), label, "tag", "tag")
    for k in study.keywords:
        if norm(k) not in universal:
            add(aliases.get(norm(k), keyword_key(k)), k.strip(), "keyword", "keyword")
    for i in study.interventions:
        if i.type in DRUG_TYPES and is_specific_drug(i.name):
            add(drug_key(i.name, i.other_names, drugs), i.name, "drug", intervention=i.name)

    return list(rows.values())


def sponsor_key(name: str | None) -> str | None:
    return norm(name) if name and name.strip() else None


def lead_sponsor_key(study: Study) -> str | None:
    return sponsor_key(study.lead_sponsor.name if study.lead_sponsor else None)


def _criteria_set(criteria: list[DisplayCriterion]) -> set[tuple[str, str]]:
    """Concept-list ids where a criterion is linked (so spellings don't matter), else its type and concept text."""
    out: set[tuple[str, str]] = set()
    for c in criteria:
        if c.concept_ids:
            out |= {("concept", i) for i in c.concept_ids}
        elif c.type != "other":
            out.add((c.type, norm(c.concept)))
    return out


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def eligibility_similarity(a: list[DisplayCriterion], b: list[DisplayCriterion]) -> float:
    """Jaccard similarity of the studies' linked concepts (see _criteria_set)."""
    return _jaccard(_criteria_set(a), _criteria_set(b))


@dataclass
class Corpus:
    """What related() compares, computed once for all studies."""
    studies: dict[str, Study]
    terms: dict[str, list[Term]]                    # each study's terms, with other_count filled in
    sharing: dict[str, set[str]]                    # term key -> the studies that have it
    criteria: dict[str, set[tuple[str, str]]]       # enriched studies only (see _criteria_set)

    @classmethod
    def build(cls, studies: list[Study], tags: dict[str, list[str]], criteria: dict[str, list[DisplayCriterion]],
              tag_labels: dict[str, str] | None = None, drugs: dict[str, DrugCodes] | None = None,
              aliases: dict[str, str] | None = None) -> Corpus:
        terms = {s.nct_id: study_terms(s, tags.get(s.nct_id, []), tag_labels or {}, drugs or {}, aliases or {})
                 for s in studies}
        sharing: dict[str, set[str]] = collections.defaultdict(set)
        for nct, ts in terms.items():
            for t in ts:
                sharing[t.key].add(nct)
        for ts in terms.values():
            for t in ts:
                t.other_count = len(sharing[t.key]) - 1
        return cls({s.nct_id: s for s in studies}, terms, dict(sharing),
                   {nct: _criteria_set(c) for nct, c in criteria.items()})


def _link(me: Study, other: Study, relation: str, reason: str, term: str | None = None) -> Related:
    return Related(
        nct_id=other.nct_id, title=other.brief_title, phase_label=other.phase.label,
        status_label=other.status.label, relation=relation, term=term, reason=reason,
        direction=direction(me, other),
    )


# Stage and line of treatment: every small cell lung cancer study has them, so they link to the filtered list from
# the topics table, not to related studies. (The same ids as pipeline.tasks.setting.SETTING_TAG_IDS.)
NO_RELATED_TAGS = {f"tag:{t}" for t in ("limited_stage", "extensive_stage", "first_line", "maintenance",
                                        "relapsed_refractory")}


def related(me: Study, corpus: Corpus, top_n: int = 10) -> list[Related]:
    """Up to ``top_n`` links per relation (per term, for shared terms), each with a plain-language reason.

    Registry keywords don't make related-study links: they are many and noisy, and the topics table links them to
    the filtered study list instead. (A keyword that matches a MeSH term or tag shares that term's key, and links.)
    """
    order = {"further_along": 0, "earlier_stage": 1, "other": 2}

    def ranked(ids) -> list[Study]:
        return sorted((corpus.studies[n] for n in ids if n != me.nct_id),
                      key=lambda s: (order[direction(me, s)], s.nct_id))[:top_n]

    links: list[Related] = []
    if sponsor := lead_sponsor_key(me):
        same = [n for n, s in corpus.studies.items() if lead_sponsor_key(s) == sponsor]
        links += [_link(me, s, "same_sponsor", f"Same lead sponsor: {me.lead_sponsor.name}") for s in ranked(same)]

    # Per term: up to top_n other studies that share it, so each term chip on the page can list them.
    for t in corpus.terms[me.nct_id]:
        if not t.key.startswith("kw:") and t.key not in NO_RELATED_TAGS:
            links += [_link(me, s, "shared_term", f"Both involve {t.label}", term=t.key) for s in ranked(corpus.sharing[t.key])]

    if (mine := corpus.criteria.get(me.nct_id)) is not None:
        scored = sorted(((score, corpus.studies[n]) for n, theirs in corpus.criteria.items() if n != me.nct_id
                         if (score := _jaccard(mine, theirs)) >= SIMILARITY_THRESHOLD), key=lambda x: (-x[0], x[1].nct_id))
        links += [_link(me, s, "similar_eligibility", f"Similar eligibility criteria ({score:.0%} overlap)")
                  for score, s in scored[:top_n]]
    return links


def enrollment_buckets(counts: list[int]) -> list[EnrollmentBucket]:
    """Four size buckets at the quartiles of the given counts; contiguous and covering 0 and up."""
    values = sorted(c for c in counts if c is not None)
    if not values:
        return []
    cuts = []
    for q in (0.25, 0.5, 0.75):
        cut = values[min(len(values) - 1, int(q * len(values)))]
        cuts.append(max(cut, cuts[-1] + 1 if cuts else 0))
    names = ["Small", "Medium", "Large", "Very large"]
    bounds = [(0, cuts[0])] + [(cuts[i] + 1, cuts[i + 1]) for i in range(2)] + [(cuts[2] + 1, None)]
    buckets = []
    for name, (lo, hi) in zip(names, bounds):
        label = f"{name} ({lo}–{hi})" if hi is not None else f"{name} ({lo}+)"
        count = sum(1 for v in values if v >= lo and (hi is None or v <= hi))
        buckets.append(EnrollmentBucket(label=label, min=lo, max=hi, count=count))
    return buckets


def bucket_for(count: int | None, buckets: list[EnrollmentBucket]) -> str | None:
    if count is None:
        return None
    for b in buckets:
        if count >= b.min and (b.max is None or count <= b.max):
            return b.label
    return None


def light_universe(universe: list[dict]) -> list[dict]:
    """The few fields the charts need, from the universe's partial records."""
    rows = []
    for raw in universe:
        p = raw.get("protocolSection", {})
        design, status = p.get("designModule", {}), p.get("statusModule", {})
        study_type = design.get("studyType", "INTERVENTIONAL")
        overall = status.get("overallStatus", "UNKNOWN")
        start = (status.get("startDateStruct") or {}).get("date")
        rows.append({
            "nct_id": p.get("identificationModule", {}).get("nctId"),
            "phase_label": phase_info(design.get("phases"), study_type).label,
            "status_group": STATUS_GROUPS.get(overall, "Unknown status"),
            "start_year": int(start[:4]) if start else None,
            "enrollment": (design.get("enrollmentInfo") or {}).get("count"),
        })
    return rows


def histograms(light: list[dict]) -> dict:
    cells = collections.Counter((r["phase_label"], r["status_group"]) for r in light)
    years = collections.Counter(r["start_year"] for r in light if r["start_year"] is not None)
    return {
        "universe_count": len(light),
        "phase_order": [p for p in PHASE_ORDER if any(r["phase_label"] == p for r in light)],
        "status_order": [s for s in STATUS_ORDER if any(r["status_group"] == s for r in light)],
        "phase_status": [{"phase_label": p, "status_group": s, "count": n} for (p, s), n in sorted(cells.items())],
        "start_year": [{"year": y, "count": n} for y, n in sorted(years.items())],
        "start_year_missing": sum(1 for r in light if r["start_year"] is None),
    }
