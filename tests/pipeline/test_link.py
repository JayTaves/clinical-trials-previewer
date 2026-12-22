import json

from pipeline.concepts import Concept, ConceptList
from pipeline.drugs import resolve, update_drug_codes
from pipeline.link import LinkDecision, LinkOut, ProposedConcept, apply_decisions, check_link, link_exact, standardization

CONCEPTS = ConceptList(version="t", concepts=[
    Concept(id="brain_metastases", label="Brain metastases", types=["comorbidity"], definition="d", synonyms=["CNS metastases"]),
    Concept(id="hepatitis_b", label="Hepatitis B", types=["comorbidity"], definition="d", synonyms=["HBV"]),
])
VARIANTS = {"untreated brain metastases": ["brain_metastases"]}


def test_exact_linking_uses_labels_synonyms_and_variants():
    linked, pending = link_exact(["CNS metastases", "Untreated brain metastases", "hbv", "ILD"], CONCEPTS, VARIANTS)
    assert {t: l.ids for t, l in linked.items()} == {
        "CNS metastases": ["brain_metastases"], "Untreated brain metastases": ["brain_metastases"], "hbv": ["hepatitis_b"]}
    assert pending == ["ILD"]


def test_single_drug_links_through_its_atc_class():
    from pipeline.drugs import DrugCodes
    concepts = ConceptList(version="t", concepts=[*CONCEPTS.concepts, Concept(
        id="pd1_pdl1_inhibitor", label="PD-1/PD-L1 inhibitor", types=["prior_therapy"], definition="d", codes={"atc": "L01FF"})])
    drugs = {"durvalumab": DrugCodes(name="durvalumab", rxcui="1919503", atc=["L01FF"]),
             "etoposide": DrugCodes(name="etoposide", rxcui="4179", atc=["L01CB"])}
    linked, pending = link_exact(["Durvalumab", "etoposide"], concepts, {}, drugs)
    assert linked["Durvalumab"].ids == ["pd1_pdl1_inhibitor"] and linked["Durvalumab"].source == "drug_class"
    assert pending == ["etoposide"]


def test_link_checks_and_learning():
    out = LinkOut(decisions=[
        LinkDecision(text="ILD", proposal=ProposedConcept(id="interstitial_lung_disease", label="Interstitial lung disease",
                                                          type="comorbidity", definition="d")),
        LinkDecision(text="spinal mets", ids=["brain_metastases"]),
    ])
    assert check_link(out, ["ILD", "spinal mets"], CONCEPTS) == []
    bad = LinkOut(decisions=[LinkDecision(text="ILD", ids=["made_up"])])
    assert any("unknown ids" in e for e in check_link(bad, ["ILD"], CONCEPTS))
    variants = dict(VARIANTS)
    links = apply_decisions(out, variants)
    assert variants["spinal mets"] == ["brain_metastases"] and links["ILD"].source == "proposal"
    stats = standardization(links, ["ILD", "spinal mets", "spinal mets"])
    assert stats["linked_share"] == 0.667 and stats["proposals"] == 1


def fake_get(responses):
    def get(url):
        for fragment, body in responses.items():
            if fragment in url:
                return json.dumps(body).encode()
        raise AssertionError(url)
    return get


def test_resolve_approved_and_investigational_drugs(tmp_path):
    get = fake_get({
        "rxcui.json?name=durvalumab": {"idGroup": {"rxnormId": ["1919503"]}},
        "rxcui.json?name=marimastat": {"idGroup": {}},
        "rxcui=1919503": {"rxclassDrugInfoList": {"rxclassDrugInfo": [
            {"rxclassMinConceptItem": {"classId": "L01FF", "className": "PD-1/PD-L1 inhibitors"}}]}},
        "term=durvalumab": {"concepts": [{"code": "C103194"}]},
        "term=marimastat": {"concepts": [{"code": "C1652"}]},
    })
    d = resolve("Durvalumab", get)
    assert (d.name, d.rxcui, d.atc, d.ncit) == ("durvalumab", "1919503", ["L01FF"], "C103194")
    path = tmp_path / "codes.json"
    assert update_drug_codes(["durvalumab", "marimastat"], path, get) == []
    assert json.loads(path.read_text())["marimastat"]["ncit"] == "C1652"


def test_drug_names_are_every_specific_drug_and_its_other_names():
    from pipeline.drugs import drug_names
    from tests.pipeline.test_aggregate import _study
    s = _study(drugs=[("DRUG", "AMG 757", ("Tarlatamab",)), ("DRUG", "Placebo", ()), ("RADIATION", "PCI", ())])
    assert drug_names([s]) == ["amg 757", "tarlatamab"]


def test_the_drugs_command_is_registered():
    from pipeline.__main__ import COMMANDS
    assert COMMANDS["drugs"][1] == "pipeline.drugs"


def test_a_failed_lookup_keeps_the_others_and_is_retried_next_run(tmp_path):
    import urllib.error

    answers = {
        "rxcui.json?name=durvalumab": {"idGroup": {}},
        "term=durvalumab": {"concepts": [{"code": "C103194"}]},
    }
    def get(url):
        if "topotecan" in url:
            raise urllib.error.URLError("connection reset")
        return fake_get(answers)(url)

    path = tmp_path / "codes.json"
    update_drug_codes(["topotecan", "durvalumab"], path, get)
    saved = json.loads(path.read_text())
    assert saved["durvalumab"]["ncit"] == "C103194"
    assert "topotecan" not in saved  # not cached as "resolves nowhere", so the next run asks again
