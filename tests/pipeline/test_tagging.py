import json
from pathlib import Path

import pytest

from pipeline.normalize import normalize
from pipeline.tags import Taxonomy, load_taxonomy
from pipeline.tasks.tagging import check_tagging, tagging_input, tagging_schema

RAW = Path(__file__).resolve().parents[1] / "fixtures" / "raw"
TAXONOMY = Taxonomy.model_validate({
    "version": "test",
    "tags": [
        {"id": "chemotherapy", "label": "Chemotherapy", "type": "treatment", "definition": "Cytotoxic drugs.", "synonyms": ["chemo"], "status": "active"},
        {"id": "immunotherapy", "label": "Immunotherapy", "type": "treatment", "definition": "Immune drugs.", "status": "active"},
        {"id": "old_tag", "label": "Old", "type": "treatment", "definition": "Retired.", "status": "deprecated"},
        {"id": "maybe", "label": "Maybe", "type": "treatment", "definition": "Under review.", "status": "candidate"},
    ],
})


@pytest.fixture
def setup():
    study = normalize(json.loads((RAW / "NCT06590857.json").read_text()))
    schema = tagging_schema(TAXONOMY)
    return study, schema, tagging_input(study)


def _out(schema, tags=(), proposals=()):
    return schema.model_validate({"tags": list(tags), "proposals": list(proposals), "fit_issues": []})


def test_schema_enum_matches_active_tags(setup):
    _, schema, _ = setup
    enum = json.dumps(schema.model_json_schema())
    assert '"chemotherapy"' in enum and '"immunotherapy"' in enum
    assert '"old_tag"' not in enum and '"maybe"' not in enum


def test_unknown_or_inactive_tag_rejected_by_schema(setup):
    _, schema, _ = setup
    for bad in ("nonexistent", "old_tag", "maybe"):
        with pytest.raises(Exception):
            _out(schema, tags=[{"tag_id": bad, "evidence_text": "x"}])


def test_evidence_must_be_substring(setup):
    study, schema, text = setup
    good = _out(schema, tags=[{"tag_id": "chemotherapy", "evidence_text": "prior chemotherapy or ADC regimens"}])
    assert check_tagging(good, TAXONOMY, text) == []
    bad = _out(schema, tags=[{"tag_id": "chemotherapy", "evidence_text": "lots of chemo drugs"}])
    assert any("lots of chemo drugs" in e for e in check_tagging(bad, TAXONOMY, text))


def test_at_most_two_proposals(setup):
    _, schema, text = setup
    p = {"label": "Radioligand therapy", "type": "treatment", "parent_id": None, "evidence_text": "SSTR-PET imaging"}
    out = _out(schema, proposals=[p, {**p, "label": "SSTR imaging"}, {**p, "label": "Third"}])
    assert any("at most 2" in e for e in check_tagging(out, TAXONOMY, text))


def test_proposal_duplicating_existing_tag_rejected(setup):
    _, schema, text = setup
    out = _out(schema, proposals=[{"label": "Chemo", "type": "treatment", "parent_id": None, "evidence_text": "SSTR-PET imaging"}])
    assert any("chemotherapy" in e for e in check_tagging(out, TAXONOMY, text))


def test_duplicate_tags_rejected(setup):
    _, schema, text = setup
    t = {"tag_id": "chemotherapy", "evidence_text": "prior chemotherapy or ADC regimens"}
    assert any("more than once" in e for e in check_tagging(_out(schema, tags=[t, t]), TAXONOMY, text))


def test_repo_taxonomy_is_valid():
    taxonomy = load_taxonomy()
    ids = [t.id for t in taxonomy.tags]
    assert len(ids) == len(set(ids))
    assert 30 <= len([t for t in taxonomy.tags if t.status == "active"]) <= 80
    assert all(t.definition for t in taxonomy.tags)
