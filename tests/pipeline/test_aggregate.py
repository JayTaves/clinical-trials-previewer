import json
from pathlib import Path

import pytest

from pipeline.aggregate import (
    direction, enrollment_buckets, eligibility_similarity, histograms, light_universe, progress_key, related, term_keys,
)
from pipeline.build import index_row
from pipeline.models import Criterion, Enrollment, PhaseInfo, StatusInfo
from pipeline.normalize import normalize

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "raw"


def _study(nct="NCT1", phases=("PHASE2",), status="RECRUITING", count=50, sponsor="Acme", mesh=(), imesh=()):
    raw = json.loads((FIXTURES / "NCT06590857.json").read_text())
    p = raw["protocolSection"]
    p["identificationModule"]["nctId"] = nct
    p["designModule"]["phases"] = list(phases)
    p["statusModule"]["overallStatus"] = status
    p["designModule"]["enrollmentInfo"] = {"count": count, "type": "ACTUAL"}
    p["sponsorCollaboratorsModule"]["leadSponsor"]["name"] = sponsor
    raw["derivedSection"]["conditionBrowseModule"]["meshes"] = [{"id": f"D{i}", "term": t} for i, t in enumerate(mesh)]
    raw["derivedSection"].setdefault("interventionBrowseModule", {})["meshes"] = [{"id": f"I{i}", "term": t} for i, t in enumerate(imesh)]
    return normalize(raw)


def test_progress_ordering():
    p2_done = _study("A", ("PHASE2",), "COMPLETED")
    p2_rec = _study("B", ("PHASE2",), "RECRUITING")
    p3 = _study("C", ("PHASE3",), "NOT_YET_RECRUITING")
    p12 = _study("D", ("PHASE1", "PHASE2"), "RECRUITING", count=10)
    na = _study("E", ("NA",), "COMPLETED")
    stopped = _study("F", ("PHASE2",), "TERMINATED")
    assert direction(p2_rec, p2_done) == "further_along"
    assert direction(p2_done, p2_rec) == "earlier_stage"
    assert direction(p2_done, p3) == "further_along"
    assert progress_key(p12)[0] == 2  # combined Phase 1/2 ranks as Phase 2
    assert direction(p2_rec, na) == "other" and direction(na, p2_rec) == "other"
    assert direction(p2_rec, stopped) == "other"  # same phase, stopped: no meaningful order
    assert direction(stopped, p3) == "further_along"  # later phase still is


def test_same_phase_and_status_falls_back_to_enrollment():
    small = _study("A", count=20)
    big = _study("B", count=200)
    assert direction(small, big) == "further_along"
    assert direction(big, small) == "earlier_stage"


def test_term_keys_skip_the_universal_condition():
    s = _study(mesh=("Small Cell Lung Carcinoma", "Lung Neoplasms"), imesh=("Etoposide",))
    keys = term_keys(s, tags=["checkpoint_inhibitor"])
    assert "mesh:D1" in keys and "mesh:I0" in keys and "tag:checkpoint_inhibitor" in keys
    assert "mesh:D0" not in keys  # every study has it, so it links nothing useful


def test_related_by_sponsor_and_term_excludes_self_and_caps():
    me = _study("ME", sponsor="Acme Oncology", imesh=("Etoposide",))
    others = [_study(f"O{i}", sponsor="ACME oncology ", imesh=("Etoposide",)) for i in range(15)]
    links = related(me, [me, *others], tags={}, criteria={}, top_n=10)
    assert all(l.nct_id != "ME" for l in links)
    assert len([l for l in links if l.relation == "same_sponsor"]) == 10
    term_links = [l for l in links if l.relation == "shared_term"]
    assert len(term_links) == 10 and {l.term for l in term_links} == {"mesh:I0"}


def test_criteria_similarity_only_for_enriched():
    a = [Criterion(line=0, section="inclusion", type="performance_status", concept="ECOG", source_text="x"),
         Criterion(line=1, section="exclusion", type="comorbidity", concept="Brain metastases", source_text="y")]
    b = [Criterion(line=0, section="inclusion", type="performance_status", concept="ecog", source_text="x")]
    assert eligibility_similarity(a, b) == pytest.approx(0.5)
    me, other = _study("ME"), _study("O1")
    links = related(me, [me, other], tags={}, criteria={"ME": a, "O1": b}, top_n=10)
    assert any(l.relation == "similar_eligibility" for l in links)
    links_unenriched = related(me, [me, other], tags={}, criteria={"ME": a}, top_n=10)
    assert not any(l.relation == "similar_eligibility" for l in links_unenriched)


def test_enrollment_buckets_cover_all_counts():
    buckets = enrollment_buckets([5, 10, 20, 30, 40, 60, 80, 120, 300, 1000])
    assert len(buckets) == 4
    assert buckets[0].min == 0 and buckets[-1].max is None
    for b1, b2 in zip(buckets, buckets[1:]):
        assert b1.max + 1 == b2.min


def test_aggregates_counts_match_universe():
    universe = json.loads(Path("data/raw/ctgov/universe.json").read_text())["studies"]
    light = light_universe(universe)
    agg = histograms(light)
    assert sum(cell["count"] for cell in agg["phase_status"]) == len(universe) == agg["universe_count"]
    assert sum(b["count"] for b in agg["start_year"]) + agg["start_year_missing"] == len(universe)


def test_index_row_marks_enriched():
    s = _study("ME")
    row = index_row(s, enrichment=None, bucket="Medium")
    assert row.enriched is False and row.summary is None and row.phase_label == "Phase 2"
