from pipeline.concepts import Concept, ConceptList
from pipeline.display import from_v1, from_v2, link_all
from pipeline.drugs import DrugCodes
from pipeline.models import Criterion, CriterionV2, TimeWindow

CONCEPTS = ConceptList(version="t", concepts=[
    Concept(id="brain_metastases", label="Brain metastases", types=["comorbidity"], definition="d"),
    Concept(id="pd1_pdl1_inhibitor", label="PD-1/PD-L1 inhibitor", types=["prior_therapy"], definition="d", codes={"atc": "L01FF"}),
])


def v1(**kw):
    return Criterion(**({"line": 0, "section": "exclusion", "type": "comorbidity", "concept": "brain metastases", "source_text": "x"} | kw))


def test_v1_effect_reads_the_three_ways_of_saying_no():
    assert from_v1(v1()).effect == "excluded"
    assert from_v1(v1(section="inclusion", operator="absent")).effect == "excluded"
    assert from_v1(v1(section="inclusion", negated=True)).effect == "excluded"
    present = from_v1(v1(section="inclusion", operator="present"))
    assert present.effect == "required" and present.operator is None


def test_v2_keeps_structure_and_named_drugs_add_their_class():
    c = CriterionV2(line=0, section="exclusion", effect="excluded", type="prior_therapy", concept="anti-PD-1 therapy",
                    drugs=["durvalumab"], source_text="x",
                    time_window=TimeWindow(relation="within", amount=6, unit="months", anchor="randomization", text="within 6 months"))
    shown = link_all([from_v2(c)], CONCEPTS, {}, {"durvalumab": DrugCodes(name="durvalumab", atc=["L01FF"])})[0]
    assert shown.time_window == "within 6 months" and shown.concept_ids == ["pd1_pdl1_inhibitor"]
