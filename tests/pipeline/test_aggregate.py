import json
from pathlib import Path

import pytest

from pipeline.aggregate import (
    Corpus, label_aliases, study_terms,
    direction, enrollment_buckets, eligibility_similarity, histograms, light_universe, progress_key, related,
)
from pipeline.build import index_row
from pipeline.drugs import DrugCodes, drug_key
from pipeline.models import DisplayCriterion
from pipeline.normalize import normalize

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "raw"


def _study(nct="NCT1", phases=("PHASE2",), status="RECRUITING", count=50, sponsor="Acme", mesh=(), imesh=(), keywords=(), drugs=()):
    raw = json.loads((FIXTURES / "NCT06590857.json").read_text())
    p = raw["protocolSection"]
    p["identificationModule"]["nctId"] = nct
    p["designModule"]["phases"] = list(phases)
    p["statusModule"]["overallStatus"] = status
    p["designModule"]["enrollmentInfo"] = {"count": count, "type": "ACTUAL"}
    p["sponsorCollaboratorsModule"]["leadSponsor"]["name"] = sponsor
    raw["derivedSection"]["conditionBrowseModule"]["meshes"] = [{"id": f"D{i}", "term": t} for i, t in enumerate(mesh)]
    raw["derivedSection"].setdefault("interventionBrowseModule", {})["meshes"] = [{"id": f"I{i}", "term": t} for i, t in enumerate(imesh)]
    p.setdefault("conditionsModule", {})["keywords"] = list(keywords)
    if drugs:
        p.setdefault("armsInterventionsModule", {})["interventions"] = [
            {"type": t, "name": n, "otherNames": list(o)} for t, n, o in drugs]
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
    keys = [t.key for t in study_terms(s, ["checkpoint_inhibitor"], {}, {}, {})]
    assert "mesh:D1" in keys and "tag:checkpoint_inhibitor" in keys
    assert "mesh:D0" not in keys  # every study has it, so it links nothing useful
    assert "mesh:I0" not in keys  # intervention MeSH terms gave way to drug keys


def test_related_by_sponsor_and_term_excludes_self_and_caps():
    me = _study("ME", sponsor="Acme Oncology", drugs=[("DRUG", "Etoposide", ())])
    others = [_study(f"O{i}", sponsor="ACME oncology ", drugs=[("DRUG", "etoposide", ())]) for i in range(15)]
    links = related(me, Corpus.build([me, *others], tags={}, criteria={}), top_n=10)
    assert all(l.nct_id != "ME" for l in links)
    assert len([l for l in links if l.relation == "same_sponsor"]) == 10
    term_links = [l for l in links if l.relation == "shared_term"]
    assert len(term_links) == 10 and {l.term for l in term_links} == {"drug:name:etoposide"}


def test_criteria_similarity_only_for_enriched():
    def crit(line, section, type, concept):
        return DisplayCriterion(lines=[line], section=section, effect="required", type=type, concept=concept, source_text="x")

    a = [crit(0, "inclusion", "performance_status", "ECOG"), crit(1, "exclusion", "comorbidity", "Brain metastases")]
    b = [crit(0, "inclusion", "performance_status", "ecog")]
    assert eligibility_similarity(a, b) == pytest.approx(0.5)
    me, other = _study("ME"), _study("O1")
    links = related(me, Corpus.build([me, other], tags={}, criteria={"ME": a, "O1": b}), top_n=10)
    assert any(l.relation == "similar_eligibility" for l in links)
    links_unenriched = related(me, Corpus.build([me, other], tags={}, criteria={"ME": a}), top_n=10)
    assert not any(l.relation == "similar_eligibility" for l in links_unenriched)


def test_enrollment_buckets_cover_all_counts():
    buckets = enrollment_buckets([5, 10, 20, 30, 40, 60, 80, 120, 300, 1000])
    assert len(buckets) == 4
    assert buckets[0].min == 0 and buckets[-1].max is None
    for b1, b2 in zip(buckets, buckets[1:]):
        assert b1.max + 1 == b2.min


def test_aggregates_counts_match_universe():
    universe = json.loads((Path(__file__).resolve().parents[2] / "data/raw/ctgov/universe.json").read_text())["studies"]
    light = light_universe(universe)
    agg = histograms(light)
    assert sum(cell["count"] for cell in agg["phase_status"]) == len(universe) == agg["universe_count"]
    assert sum(b["count"] for b in agg["start_year"]) + agg["start_year_missing"] == len(universe)


def test_index_row_marks_enriched():
    s = _study("ME")
    row = index_row(s, enrichment=None, bucket="Medium")
    assert row.enriched is False and row.summary is None and row.phase_label == "Phase 2"


CODES = {
    "tarlatamab": DrugCodes(name="tarlatamab", ncit="C142888"),
    "carboplatin": DrugCodes(name="carboplatin", rxcui="40048", ncit="C1282"),
}


def test_drug_key_is_the_nci_code_then_rxnorm_then_the_name():
    # NCI puts a drug's generic, brand and code names under one concept; RxNorm gives brands their own ids.
    codes = {
        "pembrolizumab": DrugCodes(name="pembrolizumab", rxcui="1547545", ncit="C106432"),
        "keytruda": DrugCodes(name="keytruda", rxcui="1547550", ncit="C106432"),
        "mk-3475": DrugCodes(name="mk-3475", ncit="C106432"),
        "leucovorin": DrugCodes(name="leucovorin", rxcui="6313", ncit="C607"),
        "folinic acid": DrugCodes(name="folinic acid", rxcui="6313"),
        "orphan": DrugCodes(name="orphan", rxcui="99"),
    }
    assert drug_key("Keytruda", [], codes) == drug_key("pembrolizumab", [], codes) == drug_key("MK-3475", [], codes) \
        == "drug:ncit:C106432"
    assert drug_key("Folinic acid", [], codes) == "drug:ncit:C607"  # its RxNorm id is paired with an NCI code elsewhere
    assert drug_key("Orphan", [], codes) == "drug:rxcui:99"
    assert drug_key("Placebo  Tablet", [], codes) == "drug:name:placebo tablet"


def test_a_code_name_with_only_an_nci_code_matches_its_generic():
    codes = {"tarlatamab": DrugCodes(name="tarlatamab", rxcui="2682954", ncit="C175858"),
             "amg 757": DrugCodes(name="amg 757", ncit="C175858")}
    assert drug_key("AMG 757", [], codes) == drug_key("Tarlatamab", [], codes)


def test_drug_key_uses_other_names():
    assert drug_key("AMG 757", ["tarlatamab"], CODES) == drug_key("tarlatamab", [], CODES)


def test_keyword_merges_into_matching_mesh_row():
    s = _study(mesh=["Brain Neoplasms"], keywords=["brain neoplasms", "Immunotherapy", "SCLC"])
    terms = study_terms(s, [], {}, CODES, label_aliases([s], {}))
    rows = {t.label: t for t in terms}
    assert rows["Brain Neoplasms"].sources == ["mesh", "keyword"]
    assert rows["Immunotherapy"].kind == "keyword" and rows["Immunotherapy"].key == "kw:immunotherapy"
    assert "SCLC" not in rows  # names the whole dataset, so it links nothing


def test_keyword_matching_another_studys_mesh_term_uses_its_key():
    a = _study("A", mesh=["Brain Neoplasms"])
    b = _study("B", keywords=["Brain neoplasms"])
    aliases = label_aliases([a, b], {})
    assert [t.key for t in study_terms(b, [], {}, CODES, aliases)] == [t.key for t in study_terms(a, [], {}, CODES, aliases)]


def test_a_keyword_that_joins_a_mesh_term_links_both_ways_and_plain_keywords_link_neither():
    a = _study("A", mesh=["Brain Neoplasms"], keywords=["immunotherapy"])
    b = _study("B", keywords=["Brain neoplasms", "Immunotherapy"])
    corpus = Corpus.build([a, b], {}, {}, drugs=CODES, aliases=label_aliases([a, b], {}))
    for me, other in ((a, "B"), (b, "A")):
        terms = {l.term for l in related(me, corpus) if l.relation == "shared_term" and l.nct_id == other}
        assert "mesh:D0" in terms and "kw:immunotherapy" not in terms


def test_drug_terms_only_for_drugs_and_biologicals():
    s = _study(drugs=[("DRUG", "Carboplatin", ()), ("BIOLOGICAL", "AMG 757", ("tarlatamab",)), ("RADIATION", "PCI", ())])
    drugs = [t for t in study_terms(s, [], {}, CODES, {}) if t.kind == "drug"]
    assert [(t.key, t.intervention) for t in drugs] == [("drug:ncit:C1282", "Carboplatin"), ("drug:ncit:C142888", "AMG 757")]


def test_other_count_excludes_self():
    studies = [_study(n, mesh=["Brain Neoplasms"]) for n in ("A", "B", "C")]
    corpus = Corpus.build(studies, {}, {}, drugs=CODES, aliases=label_aliases(studies, {}))
    assert corpus.terms["A"][0].other_count == 2


def test_index_row_has_terms_and_sponsor_key():
    s = _study("ME", sponsor="  Amgen   Inc ", mesh=["Brain Neoplasms"])
    row = index_row(s, enrichment=None, bucket="Medium", terms=["mesh:D0"])
    assert row.sponsor_key == "amgen inc" and row.terms == ["mesh:D0"]


def test_placebo_and_generic_treatments_are_not_drug_terms():
    s = _study(drugs=[("DRUG", "Placebo", ()), ("DRUG", "Matching placebo", ()), ("DRUG", "Chemotherapy", ()),
                      ("DRUG", "Standard of care", ()), ("DRUG", "Best Supportive Care", ()), ("DRUG", "Carboplatin", ()),
                      ("DRUG", "Standard of Care Chemotherapy", ()), ("DRUG", "standard of care endocrine therapy", ())])
    drugs = [t.key for t in study_terms(s, [], {}, CODES, {}) if t.kind == "drug"]
    assert drugs == ["drug:ncit:C1282"]


def test_terms_file_counts_studies():
    studies = [_study("A", drugs=[("DRUG", "Carboplatin", ())]), _study("B", drugs=[("DRUG", "Carboplatin", ())]), _study("C")]
    assert Corpus.build(studies, {}, {}, drugs=CODES).sharing["drug:ncit:C1282"] == {"A", "B"}


def test_index_row_phases():
    assert index_row(_study("P", phases=("PHASE1", "PHASE2")), enrichment=None, bucket=None).phases == ["PHASE1", "PHASE2"]
    assert index_row(_study("O", phases=()), enrichment=None, bucket=None).phases == []
    assert index_row(_study("N", phases=("NA",)), enrichment=None, bucket=None).phases == []


def test_index_row_limits():
    from pipeline.build import index_limits
    from pipeline.models import DisplayCriterion
    base = {"lines": [0], "section": "inclusion", "effect": "required", "type": "performance_status",
            "concept": "ECOG performance status", "concept_ids": ["ecog_performance_status"],
            "operator": "<=", "value": 1.0, "unit": "points", "source_text": "x"}
    crit = lambda **kw: DisplayCriterion(**(base | kw))  # noqa: E731
    limits = index_limits([
        crit(),
        crit(effect="excluded", concept="ANC", concept_ids=["absolute_neutrophil_count"], operator="<", value=1.5, unit="x10^9/L"),
        crit(lines=[3]),
        crit(concept_ids=[]),
        crit(operator=None, value=None),
    ])
    assert [l.model_dump() for l in limits] == [
        {"concept_id": "ecog_performance_status", "operator": "<=", "value": 1.0, "unit": "points"}]


def test_concept_summaries_carry_synonyms_and_skip_deprecated():
    from pipeline.build import concept_summaries
    from pipeline.concepts import Concept, ConceptList
    cl = ConceptList(version="t", concepts=[
        Concept(id="performance_status", label="Performance status", types=["performance_status"], definition="d", synonyms=["ECOG"]),
        Concept(id="old", label="Old", types=["other"], definition="d", status="deprecated"),
    ])
    out = concept_summaries(cl, {"performance_status": {"A", "B"}})
    assert [(c.id, c.synonyms, c.study_count) for c in out] == [("performance_status", ["ECOG"], 2)]


def test_stage_and_line_tags_make_no_related_links_but_stay_topics():
    # Every small cell lung cancer study has a stage and a line, so "Both involve Extensive stage" links say nothing.
    me, other = _study("ME"), _study("O1")
    corpus = Corpus.build([me, other], tags={"ME": ["extensive_stage", "checkpoint_inhibitor"],
                                             "O1": ["extensive_stage", "checkpoint_inhibitor"]}, criteria={})
    assert "tag:extensive_stage" in [t.key for t in corpus.terms["ME"]]
    shared = {l.term for l in related(me, corpus) if l.relation == "shared_term"}
    assert {t for t in shared if t.startswith("tag:")} == {"tag:checkpoint_inhibitor"}
