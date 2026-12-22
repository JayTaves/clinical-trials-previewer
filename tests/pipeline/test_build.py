import json
from pathlib import Path

from pipeline.build import _with_evidence, load_enrichment
from pipeline.display import Vocab
from pipeline.models import Term
from pipeline.tags import Tag, Taxonomy
from tests.pipeline.test_aggregate import _study

TAX = Taxonomy(version="t", tags=[
    Tag(id="dll3", label="DLL3 target", type="biomarker", definition="d", drugs=["tarlatamab"]),
    Tag(id="sclc_focused", label="SCLC only", type="scope", definition="d"),
])
VOCAB = Vocab.load()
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
    tags = load_enrichment(study, TAX, VOCAB, cache).tags.tags
    assert [(t.id, t.source, t.evidence_text) for t in tags] == [
        ("sclc_focused", "ai", "small cell"), ("dll3", "treatment", "Tarlatamab")]


def test_ai_evidence_wins_when_the_ai_also_assigned_the_tag(tmp_path):
    study = _study(drugs=[("DRUG", "Tarlatamab", ())])
    cache = _cache(tmp_path, [{"tag_id": "dll3", "evidence_text": "targets DLL3"}])
    tags = load_enrichment(study, TAX, VOCAB, cache).tags.tags
    assert [(t.id, t.source) for t in tags] == [("dll3", "ai")]


def test_treatment_implied_topic_rows_say_so(tmp_path):
    study = _study(drugs=[("DRUG", "Tarlatamab", ())])
    enrichment = load_enrichment(study, TAX, VOCAB, _cache(tmp_path, []))
    rows = _with_evidence([Term(key="tag:dll3", label="DLL3 target", kind="tag", sources=["tag"])], enrichment)
    assert (rows[0].sources, rows[0].evidence) == (["treatment"], "Tarlatamab")


def test_cached_ids_add_hand_picked_studies_after_the_sample(tmp_path):
    from pipeline.build import cached_ids

    (tmp_path / "manifest.json").write_text(json.dumps({"cached_ids": ["NCT2", "NCT1"]}))
    assert cached_ids(tmp_path) == ["NCT2", "NCT1"]
    (tmp_path / "added.json").write_text(json.dumps({"note": "n", "ids": ["NCT1", "NCT3"]}))
    assert cached_ids(tmp_path) == ["NCT2", "NCT1", "NCT3"]


def test_index_row_carries_whether_the_study_is_in_the_universe():
    from pipeline.build import index_row

    assert index_row(_study(), None, None).in_universe is True
    assert index_row(_study(), None, None, in_universe=False).in_universe is False


def test_run_build_writes_files_that_agree_with_each_other(tmp_path):
    from pipeline.build import run_build
    from pipeline.conditions import FILE_NAME, count_tree, write_tree
    from pipeline.models import Aggregates, ConceptsFile, ConditionTree, IndexFile, ProcessedStudy, TermsFile

    fixtures = Path(__file__).resolve().parents[1] / "fixtures" / "raw"
    raw = tmp_path / "raw"
    (raw / "studies").mkdir(parents=True)
    records = [json.loads(f.read_text()) for f in sorted(fixtures.glob("*.json"))]
    # The first study names, as a keyword, a MeSH term only a later study has: the key's kind must not depend on order.
    mesh = lambda r: {m["term"] for m in r["derivedSection"]["conditionBrowseModule"].get("meshes", [])}  # noqa: E731
    later = next(t for r in records[1:] for t in sorted(mesh(r) - mesh(records[0])) if t != "Small Cell Lung Carcinoma")
    records[0]["protocolSection"].setdefault("conditionsModule", {}).setdefault("keywords", []).append(later)
    for r in records:
        (raw / "studies" / f"{r['protocolSection']['identificationModule']['nctId']}.json").write_text(json.dumps(r))
    ids = [r["protocolSection"]["identificationModule"]["nctId"] for r in records]
    (raw / "manifest.json").write_text(json.dumps({"cached_ids": ids, "dataTimestamp": "2026-12-18"}))
    (raw / "universe.json").write_text(json.dumps({"studies": records}))
    write_tree(count_tree([["D1"]], [("C04", "D1", "Neoplasms")], "2026-12-18"), raw / FILE_NAME)
    cache = tmp_path / "cache"
    (cache / "summary").mkdir(parents=True)
    failed = {**PROV, "validation_status": "failed"}
    (cache / "summary" / f"{ids[0]}.json").write_text(json.dumps({"provenance": PROV, "output": {"summary": "Shown."}}))
    (cache / "summary" / f"{ids[1]}.json").write_text(json.dumps({"provenance": failed, "output": {"summary": "Hidden."}}))

    stats = run_build(raw=raw, cache=cache, out=tmp_path / "out", web=None)
    out = tmp_path / "out"
    index = IndexFile.model_validate_json((out / "index.json").read_text())
    terms = TermsFile.model_validate_json((out / "terms.json").read_text())
    Aggregates.model_validate_json((out / "aggregates.json").read_text())
    ConceptsFile.model_validate_json((out / "concepts.json").read_text())
    assert ConditionTree.model_validate_json((out / FILE_NAME).read_text()).total == 1
    assert stats == {"studies": len(ids), "enriched": 1, "universe": len(ids)}
    rows = {r.nct_id: r for r in index.studies}
    assert rows[ids[0]].summary == "Shown." and rows[ids[1]].summary is None  # failed results aren't shown
    study = ProcessedStudy.model_validate_json((out / "studies" / f"{ids[0]}.json").read_text())
    assert study.enrichment.summary.status == "flagged"  # no judge result
    for t in terms.terms:  # counts match the index, and a key's kind follows the key
        assert t.study_count == sum(t.key in r.terms for r in index.studies), t.key
        assert t.kind == {"mesh": "condition", "tag": "tag", "kw": "keyword", "drug": "drug"}[t.key.split(":")[0]], t.key


FULL_TAX = None


def _full_tax():
    from pipeline.tags import load_taxonomy

    global FULL_TAX
    FULL_TAX = FULL_TAX or load_taxonomy()
    return FULL_TAX


def _write(cache, task, output, nct="NCT1"):
    d = cache / task
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{nct}.json").write_text(json.dumps({"provenance": PROV, "output": output}))


SETTING = {"applies": "treatment", "applies_evidence": None, "stage": "limited", "stage_evidence": "limited-stage",
           "line": "relapsed", "lines": [], "line_evidence": "after platinum", "fit_issues": []}


def test_setting_replaces_tagging_setting_tags(tmp_path):
    _write(tmp_path, "tagging", {"tags": [{"tag_id": "extensive_stage", "evidence_text": "extensive"},
                                          {"tag_id": "sclc_focused", "evidence_text": "small cell"}],
                                 "proposals": [], "fit_issues": []})
    _write(tmp_path, "setting", SETTING)
    e = load_enrichment(_study(), _full_tax(), VOCAB, tmp_path)
    tags = {t.id: t.evidence_text for t in e.tags.tags}
    assert tags == {"sclc_focused": "small cell", "limited_stage": "limited-stage", "relapsed_refractory": "after platinum"}
    assert e.setting.stage == "limited" and e.setting.line_evidence == "after platinum"


def test_setting_only_study_is_not_enriched(tmp_path):
    from pipeline.build import index_row

    _write(tmp_path, "setting", {**SETTING, "stage": "extensive", "stage_evidence": "extensive"})
    e = load_enrichment(_study(), _full_tax(), VOCAB, tmp_path)
    assert [t.id for t in e.tags.tags] == ["extensive_stage", "relapsed_refractory"]
    row = index_row(_study(), e, None)
    assert (row.stage, row.line, row.lines, row.enriched) == ("extensive", "relapsed", ["relapsed"], False)


def test_more_than_one_line_lists_its_lines(tmp_path):
    from pipeline.build import index_row

    _write(tmp_path, "setting", {**SETTING, "line": "more_than_one", "lines": ["first_line", "relapsed"]})
    row = index_row(_study(), load_enrichment(_study(), _full_tax(), VOCAB, tmp_path), None)
    assert (row.line, row.lines) == ("more_than_one", ["first_line", "relapsed"])


def test_no_setting_result_is_not_stated():
    from pipeline.build import index_row

    row = index_row(_study(), None, None)
    assert (row.stage, row.line, row.lines) == ("not_stated", "not_stated", [])


def test_failed_setting_result_is_not_shown(tmp_path):
    d = tmp_path / "setting"
    d.mkdir()
    (d / "NCT1.json").write_text(json.dumps({"provenance": {**PROV, "validation_status": "failed"}, "output": SETTING}))
    assert load_enrichment(_study(), _full_tax(), VOCAB, tmp_path) is None


def test_start_year_and_drug_classes_on_row():
    from pipeline.build import index_row

    study = _study()
    row = index_row(study, None, None, drug_classes=["platinum", "other_chemo"])
    assert row.start_year == int(study.dates.start.value[:4]) and row.drug_classes == ["platinum", "other_chemo"]
    assert index_row(study, None, None).drug_classes == ["none"]
