import json
from pathlib import Path

from pipeline.normalize import normalize
from pipeline.tasks.summary import JudgeOut, SummaryOut, check_summary, judge_flags, run_summary, study_input, summary_flags
from tests.pipeline.fakes import FakeAnthropic, response
from pipeline.llm import LlmRunner

RAW = Path(__file__).resolve().parents[1] / "fixtures" / "raw"
REFERENCE = ("Is a 12-week program of home-delivered produce and text-message nutrition support practical "
             "for food-insecure adults with type 2 diabetes in rural Tennessee?")


def _study(nct):
    return normalize(json.loads((RAW / f"{nct}.json").read_text()))


def _out(text):
    return SummaryOut(summary=text, fit_issues=[])


def test_accepts_reference_summary():
    assert check_summary(_out(REFERENCE), _study("NCT07853703")) == []


def test_rejects_long_summary():
    long = "Does " + " ".join(["word"] * 40) + "?"
    assert any("words" in e for e in check_summary(_out(long), _study("NCT07853703")))


def test_must_be_one_question():
    errors = check_summary(_out("This study tests produce delivery. It is in Tennessee."), _study("NCT07853703"))
    assert any("question" in e for e in errors)
    assert any("one sentence" in e for e in errors)


def test_rejects_overclaim_for_feasibility():
    errors = check_summary(_out("Does fresh food delivery improve diabetes outcomes in rural Tennessee?"), _study("NCT07853703"))
    assert any("improve" in e for e in errors)


def test_improve_is_fine_for_phase3():
    text = "Does condoliase injected into the spine improve leg pain from a herniated disc compared with a sham injection?"
    assert check_summary(_out(text), _study("NCT01941563")) == []


def test_never_allowed_words():
    errors = check_summary(_out("Is this proven cure safe for adults with type 2 diabetes in Tennessee?"), _study("NCT07853703"))
    assert any("proven" in e for e in errors) and any("cure" in e for e in errors)


def test_acronyms_outside_parentheses_are_flagged_not_errors():
    jargon = "Is RYZ101 safe, and what dose works, for adults with ER+ HER2-negative breast cancer?"
    study = _study("NCT06590857")
    assert check_summary(_out(jargon), study) == []
    flags = summary_flags(_out(jargon))
    assert any("RYZ101" in f and "HER2-negative" not in f for f in flags)
    plain = "Is an experimental radiation drug (RYZ101) safe, and what dose works, for adults with advanced breast cancer?"
    assert summary_flags(_out(plain)) == []
    assert summary_flags(_out("Is an MRI scan useful for adults with HIV?")) == []


def test_fit_issues_flag():
    out = SummaryOut(summary=REFERENCE, fit_issues=[{"item": "x", "issue": "missing_info", "note": "No description."}])
    assert any("fit issue" in f for f in summary_flags(out))


def test_low_judge_score_flags():
    good = JudgeOut(faithful=5, overclaims=False, covers_population=True, covers_intervention=True, covers_design=True, notes="")
    assert judge_flags(good) == []
    assert judge_flags(good.model_copy(update={"faithful": 3}))
    assert judge_flags(good.model_copy(update={"overclaims": True}))
    assert judge_flags(good.model_copy(update={"covers_design": False}))


def test_study_input_contains_key_fields():
    text = study_input(_study("NCT07853703"))
    for needle in ("NCT07853703", "Not phased", "Completed", "Fresh produce", "Diabetes Mellitus", "Brief summary"):
        assert needle in text


def test_run_summary_calls_judge_with_summary(tmp_path):
    judge = JudgeOut(faithful=5, overclaims=False, covers_population=True, covers_intervention=True, covers_design=True, notes="ok")
    fake = FakeAnthropic([response(_out(REFERENCE)), response(judge)])
    runner = LlmRunner(fake, cache_dir=tmp_path)
    summary, judged = run_summary(runner, _study("NCT07853703"))
    assert summary.status == "passed" and judged.status == "passed"
    assert REFERENCE in fake.calls[1]["messages"][0]["content"]
    assert fake.calls[1]["output_format"] is JudgeOut


def test_a_failed_summary_is_not_judged():
    from pipeline.llm import LlmRunner
    from pipeline.tasks.summary import SummaryOut, run_summary
    from tests.pipeline.fakes import FakeAnthropic, response
    import tempfile

    bad = SummaryOut(summary="word " * 80)  # too long: fails the length check every time
    fake = FakeAnthropic([response(bad)] * 3)
    with tempfile.TemporaryDirectory() as d:
        summary, judge = run_summary(LlmRunner(fake, cache_dir=d), _study("NCT06590857"))
    assert summary.status == "failed" and judge is None and len(fake.calls) == 3


def test_the_sponsor_is_not_part_of_the_summary_input():
    # A sponsor's name is cleaned or corrected (privacy) without the study changing; that must not re-bill its summary.
    study = _study("NCT07853703")
    renamed = study.model_copy(update={"lead_sponsor": study.lead_sponsor.model_copy(update={"name": "Another Name"})})
    assert study.lead_sponsor.name not in study_input(study)
    assert study_input(renamed) == study_input(study)
