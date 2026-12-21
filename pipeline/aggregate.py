"""Cross-study derived data: chart aggregates, enrollment buckets, related-study links."""

from __future__ import annotations

import collections
import re

from pipeline.models import Criterion, EnrollmentBucket, Related, Study
from pipeline.normalize import STATUS_GROUPS, STATUS_ORDER, phase_info

# Every study in the dataset has this condition, so it links nothing.
UNIVERSAL_CONDITIONS = {"Small Cell Lung Carcinoma"}
# Order of statuses within one phase, from earliest to furthest along.
STATUS_PROGRESS = {"Not yet recruiting": 0, "Recruiting": 1, "Active, not recruiting": 2, "Completed": 3}
PHASE_ORDER = ["Early Phase 1", "Phase 1", "Phase 1/2", "Phase 2", "Phase 2/3", "Phase 3", "Phase 4",
               "Not phased", "Phase not reported", "Observational", "Expanded access"]
SIMILARITY_THRESHOLD = 0.25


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


def term_keys(study: Study, tags: list[str]) -> list[str]:
    keys = [f"mesh:{m.id}" for m in study.condition_mesh if m.term not in UNIVERSAL_CONDITIONS]
    keys += [f"mesh:{m.id}" for m in study.intervention_mesh]
    keys += [f"tag:{t}" for t in tags]
    return list(dict.fromkeys(keys))


def _sponsor_key(name: str | None) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def _criteria_set(criteria: list[Criterion]) -> set[tuple[str, str]]:
    return {(c.type, re.sub(r"\s+", " ", c.concept.strip().lower())) for c in criteria if c.type != "other"}


def eligibility_similarity(a: list[Criterion], b: list[Criterion]) -> float:
    """Jaccard similarity of (criterion type, concept) pairs."""
    sa, sb = _criteria_set(a), _criteria_set(b)
    return len(sa & sb) / len(sa | sb) if sa | sb else 0.0


def _term_label(study: Study, key: str, tag_labels: dict[str, str]) -> str:
    kind, ident = key.split(":", 1)
    if kind == "tag":
        return tag_labels.get(ident, ident)
    for m in [*study.condition_mesh, *study.intervention_mesh]:
        if m.id == ident:
            return m.term
    return ident


def _link(me: Study, other: Study, relation: str, reason: str, term: str | None = None) -> Related:
    return Related(
        nct_id=other.nct_id, title=other.brief_title, phase_label=other.phase.label,
        status_label=other.status.label, relation=relation, term=term, reason=reason,
        direction=direction(me, other),
    )


def related(
    me: Study,
    studies: list[Study],
    tags: dict[str, list[str]],
    criteria: dict[str, list[Criterion]],
    top_n: int = 10,
    tag_labels: dict[str, str] | None = None,
) -> list[Related]:
    """Up to ``top_n`` links per relation, with a plain-language reason for each."""
    tag_labels = tag_labels or {}
    others = [s for s in studies if s.nct_id != me.nct_id]
    order = {"further_along": 0, "earlier_stage": 1, "other": 2}
    links: list[Related] = []

    sponsor = _sponsor_key(me.lead_sponsor.name if me.lead_sponsor else None)
    if sponsor:
        same = [s for s in others if _sponsor_key(s.lead_sponsor.name if s.lead_sponsor else None) == sponsor]
        same.sort(key=lambda s: (order[direction(me, s)], s.nct_id))
        links += [_link(me, s, "same_sponsor", f"Same lead sponsor: {me.lead_sponsor.name}") for s in same[:top_n]]

    my_keys = term_keys(me, tags.get(me.nct_id, []))
    other_keys = {s.nct_id: set(term_keys(s, tags.get(s.nct_id, []))) for s in others}
    frequency = collections.Counter(k for keys in other_keys.values() for k in keys)
    candidates = []
    for s in others:
        shared = [k for k in my_keys if k in other_keys[s.nct_id]]
        if shared:
            rarest = min(shared, key=lambda k: (frequency[k], k))  # the most specific thing they share
            candidates.append((len(shared), -frequency[rarest], s, rarest))
    candidates.sort(key=lambda c: (-c[0], -c[1], order[direction(me, c[2])], c[2].nct_id))
    for _, _, s, key in candidates[:top_n]:
        label = _term_label(me, key, tag_labels)
        links.append(_link(me, s, "shared_term", f"Both involve {label}", term=key))

    if me.nct_id in criteria:
        scored = []
        for s in others:
            if s.nct_id in criteria:
                score = eligibility_similarity(criteria[me.nct_id], criteria[s.nct_id])
                if score >= SIMILARITY_THRESHOLD:
                    scored.append((score, s))
        scored.sort(key=lambda x: (-x[0], x[1].nct_id))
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
