from pipeline.criteria import split_criteria
from pipeline.models import CriterionV2, NonCriterion
from pipeline.tasks.eligibility_v2 import EligibilityV2Out, check_eligibility_v2

TEXT = """Inclusion Criteria:

* ECOG 0-1 or Karnofsky >= 70
* Women of childbearing potential are defined as premenopausal women.

Exclusion Criteria:

* Untreated brain metastases or leptomeningeal disease
"""
LINES = split_criteria(TEXT)


def crit(**kw):
    base = dict(line=0, section="inclusion", effect="required", type="performance_status", concept="ECOG performance status",
                operator="<=", value=1, unit="points", source_text="ECOG 0-1")
    return CriterionV2(**(base | kw))


def good():
    return EligibilityV2Out(
        criteria=[
            crit(any_of_group=1),
            crit(concept="Karnofsky performance status", operator=">=", value=70, unit="%", source_text="Karnofsky >= 70", any_of_group=1),
            crit(line=2, section="exclusion", effect="excluded", type="comorbidity", concept="brain metastases", qualifiers=["untreated"],
                 operator=None, value=None, unit=None, source_text="Untreated brain metastases"),
            crit(line=2, section="exclusion", effect="excluded", type="comorbidity", concept="leptomeningeal disease",
                 operator=None, value=None, unit=None, source_text="leptomeningeal disease"),
        ],
        non_criteria=[NonCriterion(line=1, kind="definition")],
    )


def test_lines_are_as_expected():
    assert [l.text[:20] for l in LINES] == ["ECOG 0-1 or Karnofsk", "Women of childbearin", "Untreated brain meta"]


def test_good_output_passes():
    assert check_eligibility_v2(good(), LINES) == []


def test_negative_and_joined_concepts_are_rejected():
    out = good()
    out.criteria[2].concept = "no brain metastases"
    out.criteria[3].concept = "brain metastases or leptomeningeal disease"
    errors = " | ".join(check_eligibility_v2(out, LINES))
    assert "phrased as an absence" in errors and "joins several things" in errors


def test_uncovered_line_and_lonely_group_are_rejected():
    out = good()
    out.non_criteria = []
    out.criteria[1].any_of_group = None
    errors = " | ".join(check_eligibility_v2(out, LINES))
    assert "line 1 is in neither" in errors and "any_of_group 1 has only one" in errors


def test_mixed_effect_group_is_rejected():
    out = good()
    out.criteria[1].effect = "excluded"
    assert any("mixes required and excluded" in e for e in check_eligibility_v2(out, LINES))


def test_grades_subgroups_and_unstated_anchors_are_accepted():
    from pipeline.models import TimeWindow
    out = good()
    out.criteria[2].operator, out.criteria[2].value, out.criteria[2].unit = ">=", 2, "grade"
    out.criteria[2].applies_to = "limited_stage"
    out.criteria[3].time_window = TimeWindow(relation="within", amount=5, unit="years", anchor="not_stated", text="within 5 years")
    assert check_eligibility_v2(out, LINES) == []
