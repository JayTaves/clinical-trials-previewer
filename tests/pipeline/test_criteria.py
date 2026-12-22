import json
import re
from pathlib import Path

from pipeline.criteria import clean_text, split_criteria

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "normalized"
MARKER = re.compile(r"^(\*|-|•|\d+[.)])$")
# A bare header is only header words; those (and a bare "Inclusion Criteria:" prefix before inline text) may be dropped.
BARE_HEADER = r"\W*(the\s+)?((key|main|major|general)\s+)?(inclusion|exclusion)(\s+criteria)?\W*"
HEADER = re.compile(rf"^{BARE_HEADER}$", re.IGNORECASE)
HEADER_PREFIX = re.compile(rf"^{BARE_HEADER[:-3]}\s*:\s*(?=\S)", re.IGNORECASE)


def _criteria(nct):
    return json.loads((FIXTURES / f"{nct}.json").read_text())["eligibility"]["criteria_text"]


def _content_words(text):
    """Words of every non-header line, with bullet markers removed: what the splitter must keep."""
    words = []
    for line in clean_text(text).splitlines():
        if HEADER.match(line.strip()):
            continue
        line = HEADER_PREFIX.sub("", line.strip())
        words += [w for w in line.split() if not MARKER.match(w)]
    return words


def test_splits_inclusion_exclusion_bullets():
    lines = split_criteria(_criteria("NCT07853703"))
    inclusion = [l.text for l in lines if l.section == "inclusion"]
    exclusion = [l.text for l in lines if l.section == "exclusion"]
    assert "HbA1c ≥9%" in inclusion
    assert "Food insecurity based on the 2-item Hunger Vital Sign" in inclusion
    assert exclusion[0] == "Type 1 diabetes"
    assert len(inclusion) == 8 and len(exclusion) == 4
    assert [l.index for l in lines] == list(range(len(lines)))


def test_key_prefix_numbered_lists_and_trailing_note():
    lines = split_criteria(_criteria("NCT06421636"))
    assert lines[0].section == "inclusion"
    assert lines[0].text == "Clinical diagnosis of NTDT as described in the protocol"
    assert any(l.section == "exclusion" and l.text == "Absolute contraindication to MRI" for l in lines)
    assert lines[-1].text.startswith("Note: Other protocol-defined")  # prose kept, not dropped


def test_headers_without_colon_and_nested_bullets_keep_parent():
    lines = split_criteria(_criteria("NCT06590857"))
    assert lines[0].section == "inclusion"
    assert lines[0].text.startswith("Subjects must meet all")
    parent = next(l for l in lines if l.text == "Additional inclusion criteria for Monotherapy arm:")
    child = next(l for l in lines if l.text.startswith("Measurable disease with at least 80%"))
    assert child.parent == parent.index
    assert child.section == "inclusion"
    assert parent.parent is None
    assert any(l.section == "exclusion" and l.text == "Pregnancy or breastfeeding" for l in lines)


def test_no_headers_gives_unsectioned():
    lines = split_criteria("* Adults with SCLC\n* ECOG 0-1")
    assert [(l.section, l.text) for l in lines] == [("unsectioned", "Adults with SCLC"), ("unsectioned", "ECOG 0-1")]


def test_none_or_empty_gives_empty_list():
    assert split_criteria(None) == []
    assert split_criteria("   \n\n") == []


def test_no_text_lost():
    for nct in ("NCT07853703", "NCT06421636", "NCT06590857", "NCT01941563", "NCT00993538"):
        text = _criteria(nct)
        kept = [w for l in split_criteria(text) for w in l.text.split()]
        assert kept == _content_words(text), nct


def test_clean_text_normalises_unicode_but_keeps_comparators():
    assert clean_text("HbA1c\u00a0≥ 9 %") == "HbA1c ≥ 9 %"
    assert clean_text("≤ 5 \u00b5g") == "≤ 5 \u03bcg"
    assert clean_text("a  \t b\r\nc  ") == "a b\nc"


def test_header_variants():
    text = "\n".join([
        "The inclusion criteria:",
        "* Adults",
        "Exclusion",
        "* Pregnancy",
        "Inclusion Criteria at the time of initial registration:",
        "* Untreated SCLC",
        "INCLUSION CRITERIA: - Phase I",
        "* ECOG 0-1",
        "Exclusion Criteria (THERABREAST D1)",
        "* Prior PD-1 therapy",
        "Inclusion: Age 18 or over",
    ])
    got = [(l.section, l.text) for l in split_criteria(text)]
    assert got == [
        ("inclusion", "Adults"),
        ("exclusion", "Pregnancy"),
        ("inclusion", "Inclusion Criteria at the time of initial registration:"),  # qualifier kept as context
        ("inclusion", "Untreated SCLC"),
        ("inclusion", "- Phase I"),
        ("inclusion", "ECOG 0-1"),
        ("exclusion", "Exclusion Criteria (THERABREAST D1)"),
        ("exclusion", "Prior PD-1 therapy"),
        ("inclusion", "Age 18 or over"),
    ]


def test_bullets_and_prose_are_not_headers():
    lines = split_criteria("Inclusion Criteria:\n* Inclusion in a prior trial is allowed\nExclusion of patients with brain metastases is at investigator discretion")
    assert [(l.section, l.text) for l in lines] == [
        ("inclusion", "Inclusion in a prior trial is allowed"),
        ("inclusion", "Exclusion of patients with brain metastases is at investigator discretion"),
    ]


def test_old_nci_format_stays_unsectioned():
    lines = split_criteria("DISEASE CHARACTERISTICS: Histologically proven SCLC\nPATIENT CHARACTERISTICS: Age: 18 and over")
    assert {l.section for l in lines} == {"unsectioned"}
    assert len(lines) == 2


def test_cohort_label_from_qualified_header():
    lines = split_criteria(
        "Inclusion Criteria (THERALUNG D2)\n- Age 18\nExclusion Criteria for Part B:\n- Pregnant\nInclusion Criteria:\n- ECOG 0-1"
    )
    by_text = {l.text: l.cohort for l in lines}
    assert by_text["Age 18"] == "THERALUNG D2"
    assert by_text["Inclusion Criteria (THERALUNG D2)"] == "THERALUNG D2"
    assert by_text["Pregnant"] == "Part B"
    assert by_text["ECOG 0-1"] is None


def test_time_qualifier_is_not_a_cohort():
    lines = split_criteria("Inclusion Criteria at the time of registration:\n- Age 18")
    assert all(l.cohort is None for l in lines)


def test_headers_with_leading_words_or_a_full_stop():
    # Seen in NCT04507919 and NCT05337735: without these, the exclusions that follow were read as inclusions.
    text = "\n".join([
        "Study Participant Inclusion Criteria",
        "* Adults",
        "Medical exclusion criteria",
        "* Pregnancy",
        "INCLUSION CRITERIA.",
        "* ECOG 0-1",
        "Patients meeting the exclusion criteria will be withdrawn.",
    ])
    got = [(l.section, l.text) for l in split_criteria(text)]
    assert got == [
        ("inclusion", "Adults"),
        ("exclusion", "Pregnancy"),
        ("inclusion", "ECOG 0-1"),
        ("inclusion", "Patients meeting the exclusion criteria will be withdrawn."),  # prose, not a header
    ]
