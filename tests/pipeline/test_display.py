from pipeline.concepts import Concept, ConceptList
from pipeline.display import from_v2, link_all
from pipeline.drugs import DrugCodes
from pipeline.models import CriterionV2, TimeWindow

CONCEPTS = ConceptList(version="t", concepts=[
    Concept(id="brain_metastases", label="Brain metastases", types=["comorbidity"], definition="d"),
    Concept(id="pd1_pdl1_inhibitor", label="PD-1/PD-L1 inhibitor", types=["prior_therapy"], definition="d", codes={"atc": "L01FF"}),
])


def test_v2_keeps_structure_and_named_drugs_add_their_class():
    c = CriterionV2(line=0, section="exclusion", effect="excluded", type="prior_therapy", concept="anti-PD-1 therapy",
                    drugs=["durvalumab"], source_text="x",
                    time_window=TimeWindow(relation="within", amount=6, unit="months", anchor="randomization", text="within 6 months"))
    shown = link_all([from_v2(c)], CONCEPTS, {}, {"durvalumab": DrugCodes(name="durvalumab", atc=["L01FF"])})[0]
    assert shown.time_window == "within 6 months" and shown.concept_ids == ["pd1_pdl1_inhibitor"]


def shown(**kw):
    from pipeline.models import DisplayCriterion
    base = {"lines": [0], "section": "inclusion", "effect": "required", "type": "life_expectancy",
            "concept": "life expectancy", "operator": ">=", "value": 6.0, "unit": "months", "source_text": "x"}
    return DisplayCriterion(**(base | kw))


COHORTS = {2: "D1", 39: "D2", 77: "D3", 5: "D1", 6: "D1", 44: "D2", 45: "D2"}


def test_merge_duplicates_keeps_every_line():
    from pipeline.display import merge_duplicates
    out = merge_duplicates([shown(lines=[2]), shown(lines=[39]), shown(lines=[77])], COHORTS)
    assert len(out) == 1
    assert out[0].lines == [2, 39, 77] and out[0].cohorts == ["D1", "D2", "D3"]


def test_near_duplicates_stay_separate():
    from pipeline.display import merge_duplicates
    out = merge_duplicates([shown(lines=[2]), shown(lines=[39], value=3.0)], COHORTS)
    assert [(c.value, c.cohorts) for c in out] == [(6.0, ["D1"]), (3.0, ["D2"])]


def group(lines, n, second="Karnofsky"):
    return [shown(lines=[lines[0]], type="performance_status", concept="ECOG", operator="<=", value=1.0, unit="points", any_of_group=n),
            shown(lines=[lines[1]], type="performance_status", concept=second, operator=">=", value=70.0, unit="points", any_of_group=n)]


def test_any_of_groups_merge_as_units():
    from pipeline.display import merge_duplicates
    out = merge_duplicates(group([5, 6], 1) + group([44, 45], 2), COHORTS)
    assert [(c.concept, c.lines, c.any_of_group) for c in out] == [("ECOG", [5, 44], 1), ("Karnofsky", [6, 45], 1)]
    kept = merge_duplicates(group([5, 6], 1) + group([44, 45], 2, second="Lansky"), COHORTS)
    assert len(kept) == 4 and {c.any_of_group for c in kept} == {1, 2}


def test_merge_never_drops_lines():
    from pipeline.display import merge_duplicates
    before = [shown(lines=[2]), shown(lines=[39], value=3.0), shown(lines=[77])] + group([5, 6], 1) + group([44, 45], 2)
    after = merge_duplicates(before, COHORTS)
    assert sorted(l for c in after for l in c.lines) == sorted(l for c in before for l in c.lines)


def test_groups_mixing_linked_and_unlinked_members_merge():
    from pipeline.display import merge_duplicates
    def g(lines, n):
        return [shown(lines=[lines[0]], concept="brain mets", concept_ids=["brain_metastases"], operator=None, value=None, unit=None, any_of_group=n),
                shown(lines=[lines[1]], concept="leptomeningeal disease", operator=None, value=None, unit=None, any_of_group=n)]
    out = merge_duplicates(g([5, 6], 1) + g([44, 45], 2), COHORTS)
    assert [c.lines for c in out] == [[5, 44], [6, 45]]


def test_criteria_linked_to_the_same_concepts_in_another_order_merge():
    from pipeline.display import merge_duplicates
    from pipeline.models import DisplayCriterion

    def crit(line, ids):
        return DisplayCriterion(lines=[line], section="exclusion", effect="excluded", type="prior_therapy",
                                concept=f"spelling {line}", concept_ids=ids, source_text="x")

    merged = merge_duplicates([crit(1, ["pd1", "pdl1"]), crit(9, ["pdl1", "pd1"])], {})
    assert [c.lines for c in merged] == [[1, 9]]
