import json
from pathlib import Path

from pipeline.concepts import key, link_exact, load_concepts, load_variants, matcher


def test_concept_list_is_valid():
    concepts = load_concepts()
    ids = [c.id for c in concepts.concepts]
    assert len(ids) == len(set(ids))
    assert all(c.definition for c in concepts.concepts)


def test_every_variant_maps_to_known_entries():
    ids = set(load_concepts().by_id())
    for text, mapped in load_variants().items():
        assert mapped and set(mapped) <= ids, text


def test_every_run1_concept_links_without_a_model_call():
    table = matcher(load_concepts(), load_variants())
    for path in Path("data/llm-cache/eligibility").glob("*.json"):
        for c in json.loads(path.read_text())["output"]["criteria"]:
            assert link_exact(c["concept"], table), c["concept"]


def test_key_ignores_case_and_punctuation():
    assert key("  Brain-Metastases, untreated ") == "brain metastase untreated"
    assert key("anticoagulants") == key("anticoagulant")
    table = matcher(load_concepts(), load_variants())
    assert link_exact("CNS metastases", table) == ["brain_metastases"]
