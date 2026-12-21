import json

from pipeline.build import _with_evidence, load_enrichment
from pipeline.models import Term
from pipeline.tags import Tag, Taxonomy
from tests.pipeline.test_aggregate import _study

TAX = Taxonomy(version="t", tags=[
    Tag(id="dll3", label="DLL3 target", type="biomarker", definition="d", drugs=["tarlatamab"]),
    Tag(id="sclc_focused", label="SCLC only", type="scope", definition="d"),
])
PROV = {"model": "m", "prompt_version": "p", "input_hash": "h", "generated_at": "2026-12-21T00:00:00+00:00",
        "validation_status": "passed"}


def _cache(tmp_path, tags):
    d = tmp_path / "tagging"
    d.mkdir()
    (d / "NCT1.json").write_text(json.dumps({"provenance": PROV, "output": {"tags": tags, "proposals": [], "fit_issues": []}}))
    return tmp_path


def test_listed_treatment_adds_its_tag_with_treatment_source(tmp_path):
    study = _study(drugs=[("DRUG", "Tarlatamab", ())])
    cache = _cache(tmp_path, [{"tag_id": "sclc_focused", "evidence_text": "small cell"}])
    tags = load_enrichment("NCT1", TAX, cache, study).tags.tags
    assert [(t.id, t.source, t.evidence_text) for t in tags] == [
        ("sclc_focused", "ai", "small cell"), ("dll3", "treatment", "Tarlatamab")]


def test_ai_evidence_wins_when_the_ai_also_assigned_the_tag(tmp_path):
    study = _study(drugs=[("DRUG", "Tarlatamab", ())])
    cache = _cache(tmp_path, [{"tag_id": "dll3", "evidence_text": "targets DLL3"}])
    tags = load_enrichment("NCT1", TAX, cache, study).tags.tags
    assert [(t.id, t.source) for t in tags] == [("dll3", "ai")]


def test_treatment_implied_topic_rows_say_so(tmp_path):
    study = _study(drugs=[("DRUG", "Tarlatamab", ())])
    enrichment = load_enrichment("NCT1", TAX, _cache(tmp_path, []), study)
    rows = _with_evidence([Term(key="tag:dll3", label="DLL3 target", kind="tag", sources=["tag"])], enrichment)
    assert (rows[0].sources, rows[0].evidence) == (["treatment"], "Tarlatamab")
