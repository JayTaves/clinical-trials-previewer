import json
from pathlib import Path

from pipeline.llm import LlmRunner
from pipeline.normalize import normalize
from pipeline.tasks.setting import SETTING_VERSION, SettingOut, check_setting, run_setting, setting_input, setting_tags
from pipeline.tasks.tagging import tagging_input
from tests.pipeline.fakes import FakeAnthropic, response

RAW = Path(__file__).resolve().parents[1] / "fixtures" / "raw"
TEXT = ("Phase 2 study in extensive-stage SCLC after platinum chemotherapy. Smoking cessation counselling is offered. "
        "Patients with any stage disease, untreated or previously treated, are eligible.")


def out(**kw):
    base = dict(applies="treatment", applies_evidence=None, stage="not_stated", stage_evidence=None,
                line="not_stated", lines=[], line_evidence=None)
    return SettingOut(**{**base, **kw})


def test_valid_extensive_relapsed_passes():
    assert check_setting(out(stage="extensive", stage_evidence="extensive-stage SCLC", line="relapsed",
                             line_evidence="after platinum"), TEXT) == []


def test_not_applicable_must_be_consistent():
    errs = check_setting(out(applies="not_applicable", applies_evidence="Smoking cessation", stage="extensive",
                             stage_evidence="extensive-stage SCLC", line="not_applicable"), TEXT)
    assert any("not_applicable" in e for e in errs)


def test_not_applicable_needs_evidence():
    errs = check_setting(out(applies="not_applicable", stage="not_applicable", line="not_applicable"), TEXT)
    assert any("applies_evidence" in e for e in errs)


def test_consistent_not_applicable_passes():
    assert check_setting(out(applies="not_applicable", applies_evidence="Smoking cessation counselling",
                             stage="not_applicable", line="not_applicable"), TEXT) == []


def test_evidence_must_be_exact_quote():
    errs = check_setting(out(stage="limited", stage_evidence="limited disease only"), TEXT)
    assert any("exact quote" in e for e in errs)


def test_stated_value_needs_evidence():
    errs = check_setting(out(stage="extensive"), TEXT)
    assert any("stage_evidence" in e for e in errs)


def test_more_than_one_needs_two_lines():
    assert check_setting(out(line="more_than_one", lines=["relapsed"], line_evidence="after platinum"), TEXT)
    assert check_setting(out(line="relapsed", lines=["first_line", "relapsed"], line_evidence="after platinum"), TEXT)


def test_setting_tags_for_both_and_more_than_one():
    o = out(stage="both", stage_evidence="any stage", line="more_than_one", lines=["first_line", "relapsed"],
            line_evidence="untreated or previously treated")
    assert setting_tags(o) == [("limited_stage", "any stage"), ("extensive_stage", "any stage"),
                               ("first_line", "untreated or previously treated"),
                               ("relapsed_refractory", "untreated or previously treated")]


def test_setting_tags_single_values_and_none():
    assert setting_tags(out(stage="limited", stage_evidence="x", line="maintenance", line_evidence="y")) == \
        [("limited_stage", "x"), ("maintenance", "y")]
    assert setting_tags(out()) == []


def test_input_matches_tagging_input():
    study = normalize(json.loads((RAW / "NCT06590857.json").read_text()))
    assert setting_input(study) == tagging_input(study)


def test_run_setting_uses_its_task_and_prompt(tmp_path):
    study = normalize(json.loads((RAW / "NCT06590857.json").read_text()))
    client = FakeAnthropic([response(out())])
    result = run_setting(LlmRunner(client, cache_dir=tmp_path), study)
    assert result.task == "setting" and result.status == "passed"
    assert SETTING_VERSION == "setting_v1" and "stage" in client.calls[0]["system"][0]["text"]


def test_setting_tag_ids_match_the_related_exclusions():
    from pipeline.aggregate import NO_RELATED_TAGS
    from pipeline.tasks.setting import SETTING_TAG_IDS
    assert NO_RELATED_TAGS == {f"tag:{t}" for t in SETTING_TAG_IDS}
