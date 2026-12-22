import json
from pathlib import Path

import pytest

from pipeline.drug_classes import DRUG_CLASS_ORDER, drug_classes, split_combination, unresolved_drug_names
from pipeline.drugs import DrugCodes
from pipeline.models import Intervention, MeshTerm
from pipeline.normalize import normalize
from pipeline.tags import load_taxonomy

RAW = Path(__file__).resolve().parents[1] / "fixtures" / "raw"
BASE = normalize(json.loads((RAW / "NCT05776160.json").read_text()))
TAX = load_taxonomy()
CODES = {
    "cisplatin": DrugCodes(name="cisplatin", rxcui="2555", atc=["L01XA01"]),
    "carboplatin": DrugCodes(name="carboplatin", rxcui="40048", atc=["L01XA02"]),
    "etoposide": DrugCodes(name="etoposide", rxcui="4179", atc=["L01CB01"]),
    "atezolizumab": DrugCodes(name="atezolizumab", rxcui="1792776", atc=["L01FF05"]),
    "olaparib": DrugCodes(name="olaparib", rxcui="1597582", atc=["L01XK01"]),
    "xyz-123": DrugCodes(name="xyz-123"),
}


def study_with(*interventions, ancestors=()):
    return BASE.model_copy(update={
        "interventions": [Intervention(type=t, name=n) for t, n in interventions],
        "intervention_mesh": [],
        "intervention_mesh_ancestors": [MeshTerm(id=i, term=t) for i, t in ancestors],
    })


@pytest.mark.parametrize("name", ["Cisplatin/Etoposide", "carboplatin + etoposide", "Etoposide and Cisplatin"])
def test_combination_names_give_platinum_and_other_chemo(name):
    assert drug_classes(study_with(("DRUG", name)), CODES, TAX) == ["platinum", "other_chemo"]


def test_placebo_and_supportive_care_give_none():
    assert drug_classes(study_with(("DRUG", "Placebo"), ("OTHER", "Best supportive care")), CODES, TAX) == ["none"]


def test_tarlatamab_is_dll3_not_other_targeted():
    assert drug_classes(study_with(("BIOLOGICAL", "Tarlatamab")), CODES, TAX) == ["dll3"]


def test_atezolizumab_biological_is_checkpoint():
    assert drug_classes(study_with(("BIOLOGICAL", "Atezolizumab")), CODES, TAX) == ["checkpoint"]


def test_radiation_and_unresolved_drug():
    assert drug_classes(study_with(("RADIATION", "PCI"), ("DRUG", "XYZ-123")), CODES, TAX) == ["radiation", "other_drug"]


def test_mesh_ancestor_adds_platinum():
    s = study_with(("DRUG", "Investigational combo"), ancestors=[("D017673", "Platinum Compounds")])
    assert "platinum" in drug_classes(s, CODES, TAX)


def test_parp_inhibitor_is_other_targeted_and_generic_chemo_by_keyword():
    # A name gets the first rule that fits: "platinum-based chemotherapy" is platinum, not also other chemo.
    assert drug_classes(study_with(("DRUG", "Olaparib"), ("DRUG", "Platinum-based chemotherapy")), CODES, TAX) == \
        ["platinum", "other_targeted"]
    assert drug_classes(study_with(("DRUG", "Combination chemotherapy")), CODES, TAX) == ["other_chemo"]


def test_other_type_counts_only_when_it_resolves():
    assert drug_classes(study_with(("OTHER", "Questionnaire")), CODES, TAX) == ["none"]
    assert drug_classes(study_with(("OTHER", "Etoposide")), CODES, TAX) == ["other_chemo"]


def test_split_combination():
    assert split_combination("Cisplatin/Etoposide") == ["Cisplatin", "Etoposide"]
    assert split_combination("carboplatin + etoposide, atezolizumab") == ["carboplatin", "etoposide", "atezolizumab"]
    assert split_combination("Etoposide and Cisplatin") == ["Etoposide", "Cisplatin"]
    assert split_combination("Durvalumab with tremelimumab") == ["Durvalumab", "tremelimumab"]


def test_order_and_labels():
    assert [c for c, _ in DRUG_CLASS_ORDER] == ["platinum", "other_chemo", "checkpoint", "dll3", "other_targeted",
                                               "radiation", "other_drug", "none"]
    assert dict(DRUG_CLASS_ORDER)["other_chemo"] == "Etoposide and other chemotherapy"


def test_unresolved_drug_names_counts_studies():
    counts = unresolved_drug_names([study_with(("DRUG", "XYZ-123")), study_with(("DRUG", "XYZ-123"), ("DRUG", "Cisplatin"))], CODES)
    assert counts == {"xyz-123": 2}


@pytest.mark.parametrize("name, cls", [
    ("Anlotinib Hydrochloride", "other_targeted"),   # kinase inhibitor stem, salt word stripped
    ("Trilaciclib", "other_targeted"),
    ("Bortezomib", "other_targeted"),
    ("Venetoclax", "other_targeted"),
    ("Bevacizumab", "other_targeted"),               # an antibody outside the checkpoint stems
    ("Ifinatamab deruxtecan (I-DXd)", "other_targeted"),  # an ADC, not the "-tecan" chemotherapy
    ("Serplulimab", "checkpoint"),
    ("Camrelizumab", "checkpoint"),
    ("Adebrelimab Injection", "checkpoint"),
    ("Pemetrexed", "other_chemo"),
    ("Amrubicin", "other_chemo"),
    ("nab-Paclitaxel", "other_chemo"),
    ("Gemcitabine Hydrochloride", "other_chemo"),
    ("Belotecan", "other_chemo"),
    ("Lurbinectedin", "other_chemo"),
])
def test_drug_naming_stems_classify_drugs_without_codes(name, cls):
    assert drug_classes(study_with(("DRUG", name)), {}, TAX) == [cls]


def test_supportive_drugs_stay_other():
    assert drug_classes(study_with(("DRUG", "Dexamethasone"), ("BIOLOGICAL", "Filgrastim")), {}, TAX) == ["other_drug"]


@pytest.mark.parametrize("name, classes", [
    ("carboplatin/cisplatin-etoposide", ["platinum", "other_chemo"]),
    ("etoposide plus cisplatin", ["platinum", "other_chemo"]),
    ("Durvalumab+Anlotinib+Platinum-etoposide", ["platinum", "other_chemo", "checkpoint", "other_targeted"]),
    ("SHR-1316; Carboplatin; Etoposide；Radiotherapy", ["platinum", "other_chemo", "checkpoint", "radiation"]),
    ("Carboplatin plus Irinotecan vs Carboplatin plus Etoposide", ["platinum", "other_chemo"]),
    ("Cisplatin or Carboplatin", ["platinum"]),
    ("EP", ["platinum", "other_chemo"]),            # etoposide with a platinum drug
    ("nab-Paclitaxel", ["other_chemo"]),            # a short prefix is not a second drug
    ("Platinum-based chemotherapy", ["platinum"]),  # "-based" is not a second drug
    ("PD-L1 inhibitor", ["checkpoint"]),
    ("Pazopanib", ["other_targeted"]),
])
def test_real_combination_names(name, classes):
    codes = {"shr-1316": DrugCodes(name="adebrelimab")}
    assert drug_classes(study_with(("DRUG", name)), codes, TAX) == classes
