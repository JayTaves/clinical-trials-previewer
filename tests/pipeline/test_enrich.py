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
    monkeypatch.setattr(enrich.eligibility_v3, "run_eligibility_v3", fake("eligibility_v3"))
    monkeypatch.setattr(enrich.tagging, "run_tagging", fake("tagging"))
    enrich.run_enrich(["A", "B", "C"], runner=None, workers=4)
    last_a_end = max(i for i, e in enumerate(events) if e[0] == "end" and e[1] == "A")
    first_other_start = min(i for i, e in enumerate(events) if e[0] == "start" and e[1] != "A")
    assert last_a_end < first_other_start
    assert {e[2] for e in events} == {"summary", "eligibility_v3", "tagging"}
