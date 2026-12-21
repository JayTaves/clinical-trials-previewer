import json

from pipeline.criteria import split_criteria
from pipeline.models import CriterionV3, NonCriterion
from pipeline.normalize import normalize
from pipeline.tasks.eligibility_v3 import EligibilityV3Out, check_eligibility_v3, partial_repair_v3
from tests.pipeline.test_eligibility_v2 import LINES, TEXT


def crit(**kw):
    base = dict(line=0, section="inclusion", effect="required", type="performance_status", concept="ECOG performance status",
                operator="<=", value=1, unit="points")
    return CriterionV3(**(base | kw))


def good():
    return EligibilityV3Out(
        criteria=[
            crit(any_of_group=1),
            crit(concept="Karnofsky performance status", operator=">=", value=70, unit="%", any_of_group=1),
            crit(line=2, section="exclusion", effect="excluded", type="comorbidity", concept="brain metastases",
                 qualifiers=["untreated"], operator=None, value=None, unit=None),
        ],
        non_criteria=[NonCriterion(line=1, kind="definition")],
    )


def study():
    s = normalize(json.loads(open("tests/fixtures/raw/NCT06590857.json").read()))
    return s.model_copy(update={"eligibility": s.eligibility.model_copy(update={"criteria_text": TEXT})})


def test_schema_asks_for_no_quotes():
    assert "source_text" not in json.dumps(EligibilityV3Out.model_json_schema())


def test_good_output_passes_and_the_v2_rules_still_apply():
    assert check_eligibility_v3(good(), LINES) == []
    bad = good()
    bad.criteria[2].concept = "no brain metastases"
    bad.criteria.append(crit(line=9))
    errors = check_eligibility_v3(bad, LINES)
    assert any("phrased as an absence" in e for e in errors)
    assert any("cites line 9, which does not exist" in e for e in errors)


def test_partial_repair_resends_only_the_failing_lines():
    out = good()
    out.criteria[2].concept = "no brain metastases"
    errors = check_eligibility_v3(out, LINES)
    fix = partial_repair_v3(study(), LINES)(out, errors)
    assert "[2] (exclusion)" in fix.prompt and "[0] (inclusion)" not in fix.prompt
    assert "no brain metastases" in fix.prompt and "phrased as an absence" in fix.prompt


def test_partial_repair_merge_replaces_only_those_lines_and_renumbers_groups():
    out = good()
    errors = ["concept 'no brain metastases' (line 2) is phrased as an absence; name the thing and set effect 'excluded'"]
    fix = partial_repair_v3(study(), LINES)(out, errors)
    new = EligibilityV3Out(criteria=[
        crit(line=2, section="exclusion", effect="excluded", type="comorbidity", concept="brain metastases", operator=None, value=None, unit=None, any_of_group=1),
        crit(line=2, section="exclusion", effect="excluded", type="comorbidity", concept="leptomeningeal disease", operator=None, value=None, unit=None, any_of_group=1),
    ])
    merged = fix.merge(new)
    assert [c.concept for c in merged.criteria if c.line == 0] == ["ECOG performance status", "Karnofsky performance status"]
    assert [c.concept for c in merged.criteria if c.line == 2] == ["brain metastases", "leptomeningeal disease"]
    assert {c.any_of_group for c in merged.criteria if c.line == 2} == {2}  # 1 is already taken by line 0's group
    assert merged.non_criteria == out.non_criteria


def test_a_group_error_resends_every_line_in_the_group():
    out = good()
    out.criteria[1].line = 2  # the pair now spans lines 0 and 2
    fix = partial_repair_v3(study(), LINES)(out, ["any_of_group 1 has only one criterion; alternatives need at least two"])
    assert "[0] (inclusion)" in fix.prompt and "[2] (exclusion)" in fix.prompt


def test_an_error_with_no_line_falls_back_to_a_full_repair():
    assert partial_repair_v3(study(), LINES)(good(), ["something about the whole answer"]) is None


def test_build_shows_v3_criteria_with_their_line_text(tmp_path):
    from pipeline.build import load_enrichment
    from pipeline.tags import load_taxonomy
    out = good()
    (tmp_path / "eligibility_v3").mkdir()
    (tmp_path / "eligibility_v3" / "NCT06590857.json").write_text(json.dumps({
        "output": out.model_dump(mode="json"),
        "provenance": {"model": "claude-opus-5-5", "prompt_version": "eligibility_v3", "input_hash": "x",
                       "generated_at": "2026-12-21T00:00:00+00:00", "validation_status": "passed"},
    }))
    e = load_enrichment("NCT06590857", load_taxonomy(), cache=tmp_path, study=study()).eligibility
    assert e.version == "v2" and e.provenance.prompt_version == "eligibility_v3"
    brain = next(c for c in e.criteria if c.concept == "brain metastases")
    assert brain.source_text == LINES[2].text


def test_a_joined_concept_fails_and_is_repaired_line_by_line():
    out = good()
    out.criteria[2].concept = "ascites or pleural effusion"
    errors = check_eligibility_v3(out, LINES)
    assert any("joins several things" in e and "line 2" in e for e in errors)
    assert "[2] (exclusion)" in partial_repair_v3(study(), LINES)(out, errors).prompt


def test_the_cache_key_changes_when_the_checks_change():
    from pipeline.tasks import eligibility_v3 as v3
    seen = {}

    class Stub:
        def run(self, **kw):
            seen.update(kw)

    v3.run_eligibility_v3(Stub(), study())
    assert seen["prompt_version"] == f"eligibility_v3+checks{v3.ELIGIBILITY_V3_CHECKS}" and v3.ELIGIBILITY_V3_CHECKS >= 2


def test_only_the_core_fields_are_required_and_the_prompt_says_to_leave_out_the_rest():
    from pipeline.tasks.eligibility import PROMPTS
    required = EligibilityV3Out.model_json_schema()["$defs"]["CriterionV3"]["required"]
    assert sorted(required) == ["concept", "effect", "line", "section", "type"]
    assert "Leave out any field that doesn't apply" in (PROMPTS / "eligibility_v3.md").read_text()


def test_enrich_takes_a_model_and_cache_folder():
    import argparse
    from pipeline import enrich
    parser = argparse.ArgumentParser(); enrich.configure(parser)
    args = parser.parse_args(["--model", "claude-sonnet-5-6", "--cache-dir", "/tmp/x"])
    assert args.model == "claude-sonnet-5-6" and str(args.cache_dir) == "/tmp/x"


def test_tagging_and_the_judge_run_on_sonnet_unless_a_model_is_named():
    import argparse
    from pipeline import enrich
    parser = argparse.ArgumentParser(); enrich.configure(parser)
    runner = enrich.make_runner(None, parser.parse_args([]))
    assert [runner.model_for(t) for t in ("summary", "eligibility_v3", "tagging", "judge")] == \
        ["claude-opus-5-5", "claude-opus-5-5", "claude-sonnet-5-6", "claude-sonnet-5-6"]
    runner = enrich.make_runner(None, parser.parse_args(["--model", "claude-sonnet-5-6"]))
    assert {runner.model_for(t) for t in ("summary", "eligibility_v3", "tagging", "judge")} == {"claude-sonnet-5-6"}


def test_a_line_error_inside_a_group_resends_the_whole_group():
    # Re-sending only line 2 would split its group from line 0, and the merge would fail the group check.
    out = good()
    out.criteria[1].line = 2  # the pair now spans lines 0 and 2
    out.criteria[2].concept = "no brain metastases"
    fix = partial_repair_v3(study(), LINES)(out, check_eligibility_v3(out, LINES))
    assert "[0] (inclusion)" in fix.prompt and "[2] (exclusion)" in fix.prompt


def test_a_repair_does_not_repeat_fit_issues():
    from pipeline.models import FitIssue

    issue = FitIssue(item="Able to swallow pills", issue="no_good_fit", note="No type covers it.")
    out = good().model_copy(update={"fit_issues": [issue]})
    fix = partial_repair_v3(study(), LINES)(out, ["concept 'x' (line 2) is phrased as an absence"])
    assert fix.merge(EligibilityV3Out(criteria=[], fit_issues=[issue])).fit_issues == [issue]
