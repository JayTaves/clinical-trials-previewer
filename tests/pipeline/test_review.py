import json

from pipeline.enrich import estimate, read_sample_ids
from pipeline.review import cluster_labels, load_results, render_review


def _write(cache, task, nct, status="passed", cost=0.02, flags=(), output=None, repairs=0):
    path = cache / task / f"{nct}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "input_hash": "h", "output": output or {}, "errors": [], "flags": list(flags), "repairs": repairs,
        "usage": {"input_tokens": 1000, "output_tokens": 500}, "cost_usd": cost,
        "provenance": {"model": "claude-opus-5-5", "prompt_version": f"{task}_v1", "input_hash": "h",
                       "generated_at": "2026-12-21T00:00:00+00:00", "validation_status": status},
    }))


def test_proposals_clustered_case_insensitive():
    clusters = cluster_labels(["Food insecurity", "food-insecurity", "Rural setting"])
    assert clusters[0] == ("food insecurity", 2, ["Food insecurity", "food-insecurity"])
    assert clusters[1][1] == 1


def test_review_counts_and_cost(tmp_path):
    for nct in ("NCT1", "NCT2"):
        _write(tmp_path, "summary", nct, output={"summary": "Is it safe?", "fit_issues": []})
        _write(tmp_path, "judge", nct, output={"faithful": 5, "overclaims": False, "covers_population": True,
                                               "covers_intervention": True, "covers_design": True, "notes": ""})
    _write(tmp_path, "eligibility", "NCT1", status="flagged", flags=["1 fit issue(s) reported"], repairs=1,
           output={"criteria": [], "fit_issues": [{"item": "Note: other criteria apply", "issue": "no_good_fit", "note": "Not a criterion."}]})
    _write(tmp_path, "tagging", "NCT1", status="failed", cost=0.03,
           output={"tags": [], "proposals": [{"label": "Radioligand", "type": "treatment", "parent_id": None, "evidence_text": "x"}], "fit_issues": []})
    results = load_results(["NCT1", "NCT2"], tmp_path)
    report = render_review(results, ids=["NCT1", "NCT2"])
    assert "| summary | 2 | 2 | 0 | 0 | 0 |" in report
    assert "| eligibility | 1 | 0 | 1 | 0 | 0 |" in report
    assert "| tagging | 1 | 0 | 0 | 1 | 0 |" in report
    assert "$0.1300" in report  # 0.02*2 + 0.02*2 + 0.02 + 0.03
    assert "Radioligand" in report and "Note: other criteria apply" in report
    assert "NCT2: missing eligibility" in report


def test_read_sample_ids_ignores_comments(tmp_path):
    f = tmp_path / "ids.txt"
    f.write_text("# header\nNCT00000001  # why\n\nNCT00000002\n")
    assert read_sample_ids(f) == ["NCT00000001", "NCT00000002"]


def test_estimate_is_positive_and_scales():
    small = estimate([{"summary": 4000, "judge": 4000, "eligibility": 4000, "tagging": 8000}], "claude-opus-5-5")
    big = estimate([{"summary": 4000, "judge": 4000, "eligibility": 4000, "tagging": 8000}] * 2, "claude-opus-5-5")
    assert 0 < small["cost_usd"] < big["cost_usd"]


def test_review_prefers_v3_eligibility_and_falls_back_to_v1(tmp_path):
    _write(tmp_path, "eligibility", "NCT1", cost=0.5)
    _write(tmp_path, "eligibility", "NCT2", cost=0.5)
    _write(tmp_path, "eligibility_v3", "NCT2", cost=0.1)
    results = load_results(["NCT1", "NCT2"], cache_dir=tmp_path)
    assert results["eligibility"]["NCT1"]["cost_usd"] == 0.5 and results["eligibility"]["NCT2"]["cost_usd"] == 0.1


def test_estimate_prices_each_task_on_its_own_model():
    from pipeline.enrich import TASK_MODELS
    from pipeline.review import ESTIMATE_PER_STUDY
    chars = [{"summary": 4000, "judge": 4000, "eligibility": 4000, "tagging": 8000}]
    assert estimate(chars, "claude-opus-5-5", TASK_MODELS)["cost_usd"] < estimate(chars, "claude-opus-5-5")["cost_usd"]
    assert ESTIMATE_PER_STUDY == 0.132
