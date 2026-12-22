import json
from pathlib import Path

from pipeline.concepts import key, load_concepts, load_variants, matcher

CACHE = Path(__file__).resolve().parents[2] / "data" / "llm-cache"


def test_concept_list_is_valid():
    concepts = load_concepts()
    ids = [c.id for c in concepts.concepts]
    assert len(ids) == len(set(ids))
    assert all(c.definition for c in concepts.concepts)


def test_every_variant_maps_to_known_entries():
    ids = set(load_concepts().by_id())
    for text, mapped in load_variants().items():
        assert mapped and set(mapped) <= ids, text


def test_most_shown_concepts_link_without_a_model_call():
    # A floor, not a target: it catches a vocabulary change that breaks linking for many criteria.
    table = matcher(load_concepts(), load_variants())
    concepts = [c["concept"] for task in ("eligibility_v2", "eligibility_v3")
                for path in (CACHE / task).glob("*.json") for c in json.loads(path.read_text())["output"]["criteria"]]
    assert len(concepts) > 1000
    assert sum(key(c) in table for c in concepts) / len(concepts) > 0.5


def test_key_ignores_case_and_punctuation():
    assert key("  Brain-Metastases, untreated ") == "brain metastase untreated"
    assert key("anticoagulants") == key("anticoagulant")
    table = matcher(load_concepts(), load_variants())
    assert table.get(key("CNS metastases")) == ["brain_metastases"]
