import json
from pathlib import Path

from pipeline.criteria import split_criteria
from pipeline.models import FitIssue
from pipeline.normalize import normalize
from pipeline.tasks.eligibility import Criterion, EligibilityOut, check_eligibility, eligibility_flags, eligibility_input

RAW = Path(__file__).resolve().parents[1] / "fixtures" / "raw"


def _study(nct):
    return normalize(json.loads((RAW / f"{nct}.json").read_text()))


def _crit(line, source_text, **kw):
    base = dict(line=line, section="inclusion", type="other", concept="x", operator=None, value=None, unit=None,
                time_window=None, negated=False, source_text=source_text)
    return Criterion(**{**base, **kw})


def _full(study, lines, overrides=None):
    """A valid extraction: one 'other' criterion quoting each line, with optional replacements by line index."""
    overrides = overrides or {}
    return EligibilityOut(
        criteria=[overrides.get(l.index, _crit(l.index, l.text, section=l.section if l.section != "unsectioned" else "inclusion"))
                  for l in lines],
        fit_issues=[],
    )


def test_valid_extraction_passes():
    study = _study("NCT07853703")
    lines = split_criteria(study.eligibility.criteria_text)
    hba1c = next(l for l in lines if l.text == "HbA1c ≥9%")
    out = _full(study, lines, {hba1c.index: _crit(hba1c.index, "HbA1c ≥9%", type="lab_threshold", concept="HbA1c",
                                                    operator=">=", value=9, unit="%")})
    assert check_eligibility(out, lines, study) == []


def test_source_text_must_be_substring():
    study = _study("NCT07853703")
    lines = split_criteria(study.eligibility.criteria_text)
    out = _full(study, lines, {2: _crit(2, "HbA1c above 9 percent")})
    errors = check_eligibility(out, lines, study)
    assert any("HbA1c above 9 percent" in e and "line 2" in e for e in errors)


def test_unicode_substring_uses_cleaned_text():
    study = _study("NCT07853703")
    study.eligibility.criteria_text = "Inclusion Criteria:\n* HbA1c\u00a0≥9%"
    lines = split_criteria(study.eligibility.criteria_text)
    out = EligibilityOut(criteria=[_crit(0, "HbA1c ≥9%", type="lab_threshold", concept="HbA1c", operator=">=", value=9, unit="%")], fit_issues=[])
    assert check_eligibility(out, lines, study) == []


def test_unit_must_be_known():
    study = _study("NCT07853703")
    lines = split_criteria(study.eligibility.criteria_text)
    for unit, ok in (("%", True), ("mg/dL", True), ("years", True), ("x ULN", True), ("percent-ish", False)):
        out = _full(study, lines, {2: _crit(2, "HbA1c ≥9%", type="lab_threshold", operator=">=", value=9, unit=unit)})
        assert (check_eligibility(out, lines, study) == []) is ok, unit


def test_operator_and_value_go_together():
    study = _study("NCT07853703")
    lines = split_criteria(study.eligibility.criteria_text)
    out = _full(study, lines, {2: _crit(2, "HbA1c ≥9%", operator=">=", value=None)})
    assert any("value" in e for e in check_eligibility(out, lines, study))


def test_section_must_match_unless_unsectioned():
    study = _study("NCT07853703")
    lines = split_criteria(study.eligibility.criteria_text)
    type1 = next(l for l in lines if l.text == "Type 1 diabetes")
    out = _full(study, lines, {type1.index: _crit(type1.index, "Type 1 diabetes", section="inclusion")})
    assert any("exclusion" in e for e in check_eligibility(out, lines, study))
    lines_u = split_criteria("* Adults with SCLC\n* No prior chemotherapy")
    out_u = EligibilityOut(criteria=[_crit(0, "Adults with SCLC", section="inclusion"),
                                     _crit(1, "No prior chemotherapy", section="exclusion")], fit_issues=[])
    assert check_eligibility(out_u, lines_u, study) == []


def test_every_line_accounted_for():
    study = _study("NCT07853703")
    lines = split_criteria(study.eligibility.criteria_text)
    out = _full(study, lines)
    out.criteria = [c for c in out.criteria if c.line != 3]
    errors = check_eligibility(out, lines, study)
    assert any("line 3" in e and "not covered" in e for e in errors)
    out.fit_issues = [FitIssue(item=lines[3].text, issue="no_good_fit", note="No type fits.")]
    assert check_eligibility(out, lines, study) == []


def test_container_lines_need_no_criterion():
    study = _study("NCT06590857")
    lines = split_criteria(study.eligibility.criteria_text)
    containers = {l.index for l in lines if l.text.endswith(":") or any(c.parent == l.index for c in lines)}
    out = _full(study, lines)
    out.criteria = [c for c in out.criteria if c.line not in containers]
    assert check_eligibility(out, lines, study) == []


def test_line_index_must_exist():
    study = _study("NCT07853703")
    lines = split_criteria(study.eligibility.criteria_text)
    out = _full(study, lines)
    out.criteria.append(_crit(999, "x"))
    assert any("999" in e for e in check_eligibility(out, lines, study))


def test_age_disagreement_is_a_flag():
    study = _study("NCT07853703")  # minimumAge 18 Years
    lines = split_criteria(study.eligibility.criteria_text)
    out = _full(study, lines, {0: _crit(0, "Age 18 years or older", type="age", operator=">=", value=21, unit="years")})
    assert check_eligibility(out, lines, study) == []
    assert any("minimumAge" in f for f in eligibility_flags(out, study))
    agree = _full(study, lines, {0: _crit(0, "Age 18 years or older", type="age", operator=">=", value=18, unit="years")})
    assert eligibility_flags(agree, study) == []


def test_input_numbers_lines_with_sections_and_parents():
    study = _study("NCT06590857")
    lines = split_criteria(study.eligibility.criteria_text)
    text = eligibility_input(study, lines)
    child = next(l for l in lines if l.parent is not None)
    assert f"[{child.index}] (inclusion, under [{child.parent}])" in text
    assert "Structured registry fields" in text
