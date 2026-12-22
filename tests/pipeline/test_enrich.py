import threading
import time

from pipeline import enrich


def test_first_study_finishes_before_the_rest_start_so_their_prompts_hit_the_cache(monkeypatch):
    events, lock = [], threading.Lock()

    def fake(name):
        def run(runner, study, *rest):
            with lock:
                events.append(("start", study, name))
            time.sleep(0.01)
            with lock:
                events.append(("end", study, name))
            return (None, None) if name == "summary" else None
        return run

    monkeypatch.setattr(enrich, "load_study", lambda nct: nct)
    monkeypatch.setattr(enrich, "load_taxonomy", lambda: None)
    monkeypatch.setattr(enrich.summary, "run_summary", fake("summary"))
    monkeypatch.setattr(enrich.eligibility, "run_eligibility", fake("eligibility_v3"))
    monkeypatch.setattr(enrich.tagging, "run_tagging", fake("tagging"))
    monkeypatch.setattr(enrich.setting, "run_setting", fake("setting"))
    enrich.run_enrich(["A", "B", "C"], runner=None, workers=4)
    last_a_end = max(i for i, e in enumerate(events) if e[0] == "end" and e[1] == "A")
    first_other_start = min(i for i, e in enumerate(events) if e[0] == "start" and e[1] != "A")
    assert last_a_end < first_other_start
    assert {e[2] for e in events} == {"summary", "eligibility_v3", "tagging", "setting"}


def test_spending_is_totalled_and_the_cap_stops_new_work(monkeypatch):
    from pipeline.llm import TaskResult
    from pipeline.models import Provenance

    calls = []

    def paid(name):
        def run(runner, study, *rest):
            calls.append((study, name))
            r = TaskResult(task=name, nct_id=study, output=None, status="passed", cost_usd=1.0,
                           provenance=Provenance(model="m", prompt_version="v", input_hash="h",
                                                 generated_at="2026-12-21T00:00:00+00:00", validation_status="passed"))
            return (r, None) if name == "summary" else r
        return run

    monkeypatch.setattr(enrich, "load_study", lambda nct: nct)
    monkeypatch.setattr(enrich, "load_taxonomy", lambda: None)
    monkeypatch.setattr(enrich.summary, "run_summary", paid("summary"))
    monkeypatch.setattr(enrich.eligibility, "run_eligibility", paid("eligibility_v3"))
    monkeypatch.setattr(enrich.tagging, "run_tagging", paid("tagging"))
    monkeypatch.setattr(enrich.setting, "run_setting", paid("setting"))
    results = enrich.run_enrich(["A", "B"], runner=None, max_cost=2.5, workers=1)
    assert len(results) == 4  # A's four calls cost $4, over the cap, so B never starts
    assert {c[0] for c in calls} == {"A"}


def test_a_job_that_raises_stops_new_work_and_keeps_what_was_done(monkeypatch, capsys):
    import pytest

    calls = []

    def boom(runner, study, *rest):
        calls.append(study)
        raise RuntimeError("API down")

    monkeypatch.setattr(enrich, "load_study", lambda nct: nct)
    monkeypatch.setattr(enrich, "load_taxonomy", lambda: None)
    monkeypatch.setattr(enrich.summary, "run_summary", boom)
    monkeypatch.setattr(enrich.eligibility, "run_eligibility", lambda r, s: None)
    monkeypatch.setattr(enrich.tagging, "run_tagging", lambda r, s, t: None)
    with pytest.raises(RuntimeError):
        enrich.run_enrich(["A", "B", "C", "D"], runner=None, workers=1)
    assert calls == ["A"]  # the first study's failure stops the queued studies from running and billing
    assert "API down" in capsys.readouterr().err


def test_input_chars_include_the_setting_task():
    import json
    from pathlib import Path
    from pipeline.normalize import normalize
    from pipeline.tags import load_taxonomy
    raw = Path(__file__).resolve().parents[1] / "fixtures" / "raw" / "NCT06590857.json"
    chars = enrich.input_chars(normalize(json.loads(raw.read_text())), load_taxonomy())
    assert chars["setting"] > 0 and "setting" in enrich.EXPECTED_OUTPUT
