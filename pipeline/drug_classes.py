"""Drug class per study, from codes and the registry's own terms; no AI.

A study's classes say what kinds of treatment it tests: platinum chemotherapy, a checkpoint inhibitor, a
DLL3-targeted drug, radiation... A study can be in several. Each drug name is classed by the first rule that
fits: the tag list's drug lists, then ATC codes (from RxNorm), then keywords in the name, then the
stems drug names are built from ("-tinib", "-limab", "-tecan"). The registry's
intervention MeSH terms and their ancestors add classes for investigational drugs that have no ATC code.
"""

from __future__ import annotations

import collections
import re

from pipeline.aggregate import NOT_DRUGS, is_specific_drug
from pipeline.drugs import DrugCodes, norm
from pipeline.models import DrugClass, Study
from pipeline.tags import Taxonomy

DRUG_CLASS_ORDER: list[tuple[DrugClass, str]] = [
    ("platinum", "Platinum chemotherapy"),
    ("other_chemo", "Etoposide and other chemotherapy"),
    ("checkpoint", "Checkpoint inhibitor"),
    ("dll3", "DLL3-targeted"),
    ("other_targeted", "Other targeted or antibody"),
    ("radiation", "Radiation"),
    ("other_drug", "Other or unclassified drug"),
    ("none", "No drug or radiation listed"),
]
_RANK = {c: i for i, (c, _) in enumerate(DRUG_CLASS_ORDER)}

DRUG_TYPES = {"DRUG", "BIOLOGICAL", "COMBINATION_PRODUCT", "GENETIC"}
# Tag-list drug lists, checked in this order: DLL3 before the T-cell engager and ADC lists it overlaps.
TAG_CLASSES: list[tuple[str, DrugClass]] = [
    ("dll3", "dll3"), ("checkpoint_inhibitor", "checkpoint"), ("t_cell_engager", "other_targeted"),
    ("antibody_drug_conjugate", "other_targeted"), ("b7h3", "other_targeted"), ("trop2", "other_targeted"),
]
ATC_CLASSES: list[tuple[str, DrugClass]] = [  # longest prefix first
    ("L01XA", "platinum"), ("L01XX", "other_chemo"), ("L01XK", "other_targeted"), ("L01XC", "other_targeted"),
    ("L01FF", "checkpoint"), ("L01A", "other_chemo"), ("L01B", "other_chemo"), ("L01C", "other_chemo"),
    ("L01D", "other_chemo"), ("L01E", "other_targeted"), ("L01F", "other_targeted"),
]
KEYWORD_CLASSES: list[tuple[str, DrugClass]] = [
    ("platin", "platinum"), ("etoposide", "other_chemo"), ("topotecan", "other_chemo"),
    ("irinotecan", "other_chemo"), ("chemotherapy", "other_chemo"),
    ("pd-1", "checkpoint"), ("pd-l1", "checkpoint"), ("ctla-4", "checkpoint"), ("radiotherapy", "radiation"),
]
# International nonproprietary name stems, for investigational drugs with no ATC code. Checked in order:
# antibody-drug conjugates before the "-tecan" chemotherapy stem their payload names share, and the checkpoint
# antibody stems before other antibodies.
STEM_CLASSES: list[tuple[re.Pattern[str], DrugClass]] = [(re.compile(p), c) for p, c in [
    (r"(deruxtecan|govitecan|vedotin|tesirine|mertansine|emtansine)\b", "other_targeted"),
    (r"(limab|lizumab|lumab|limumab)\b", "checkpoint"),
    (r"mab\b", "other_targeted"),
    (r"(tinib|anib|ciclib|parib|lisib|rafenib|zomib|toclax|sertib)\b", "other_targeted"),
    (r"(taxel|rubicin|tecan|trexed|citabine|ectedin|temozolomide|vincristine|vinorelbine|phosphamide|fosfamide|"
     r"mitomycin|bendamustine|methotrexate|fluorouracil)\b", "other_chemo"),
]]
# Short names for platinum doublets (etoposide or irinotecan with cisplatin or carboplatin): both classes.
REGIMEN_ABBREVIATIONS = {"ep", "pe", "ec", "ce", "ip"}
_FORM_WORDS = re.compile(r"\b(hydrochloride|mesylate|maleate|citrate|tartrate|sodium|for injection|injection|"
                         r"tablets?|capsules?)\b|\([^)]*\)")


def _bare(name: str) -> str:
    """ "Anlotinib Hydrochloride Capsules (AL3818)" -> "anlotinib": salt, dosage-form and bracketed words removed."""
    return re.sub(r"\s+", " ", _FORM_WORDS.sub(" ", name)).strip()


MESH_CLASSES: dict[str, DrugClass] = {
    "platinum compounds": "platinum", "cisplatin": "platinum", "carboplatin": "platinum",
    "immune checkpoint inhibitors": "checkpoint",
}
# Separators between drugs in one intervention name, and a hyphen between two drug words ("platinum-etoposide"),
# but not a short prefix ("nab-paclitaxel") or "-based".
_SPLIT = re.compile(r"\s*(?:/|\+|,|;|；|\band\b|\bwith\b|\bplus\b|\bvs\b\.?|\bversus\b|\bor\b)\s*"
                    r"|(?<=[a-z]{4})-(?=[a-z]{4})(?!based\b)", re.IGNORECASE)


def split_combination(name: str) -> list[str]:
    """ "Cisplatin/Etoposide" -> ["Cisplatin", "Etoposide"]; also +, commas, semicolons, and, with, plus, or, vs."""
    return [p for p in _SPLIT.split(name.strip()) if p]


def _tag_lists(taxonomy: Taxonomy) -> list[tuple[set[str], DrugClass]]:
    by_id = taxonomy.by_id()
    return [({norm(d) for d in by_id[tid].drugs}, cls) for tid, cls in TAG_CLASSES if tid in by_id]


def _class_of(part: str, codes: dict[str, DrugCodes], lists: list[tuple[set[str], DrugClass]]) -> DrugClass | None:
    """The class of one drug name, or None when nothing but "other_drug" fits."""
    n = norm(part)
    bare = _bare(n)
    for names, cls in lists:
        if n in names or bare in names:
            return cls
    for code in (codes[n].atc if n in codes else []):
        for prefix, cls in ATC_CLASSES:
            if code.startswith(prefix):
                return cls
    for word, cls in KEYWORD_CLASSES:
        if word in n:
            return cls
    if bare in REGIMEN_ABBREVIATIONS:
        return "platinum"
    for pattern, cls in STEM_CLASSES:
        if pattern.search(bare):
            return cls
    if n in codes and (resolved := norm(codes[n].name)) != n:  # a code name ("SHR-1316") looked up to its drug
        return _class_of(resolved, {}, lists)
    return None


def _resolves(name: str, codes: dict[str, DrugCodes]) -> bool:
    c = codes.get(norm(name))
    return bool(c and (c.rxcui or c.ncit))


def drug_classes(study: Study, codes: dict[str, DrugCodes], taxonomy: Taxonomy) -> list[DrugClass]:
    lists = _tag_lists(taxonomy)
    found: set[DrugClass] = set()
    for i in study.interventions:
        if i.type == "RADIATION":
            found.add("radiation")
            continue
        parts = [p for p in split_combination(i.name) if is_specific_drug(p) and norm(p) not in NOT_DRUGS]
        if i.type == "OTHER":  # "Other" holds questionnaires and procedures too: only a name that resolves is a drug
            parts = [p for p in parts if _resolves(p, codes) or _class_of(p, codes, lists)]
        elif i.type not in DRUG_TYPES:
            continue
        for p in parts:
            if _bare(norm(p)) in REGIMEN_ABBREVIATIONS:
                found.update(("platinum", "other_chemo"))
                continue
            cls = _class_of(p, codes, lists)
            if cls is None:  # try the intervention's other names before giving up
                cls = next((c for o in i.other_names if (c := _class_of(o, codes, lists))), None)
            found.add(cls or "other_drug")
    for m in [*study.intervention_mesh, *study.intervention_mesh_ancestors]:
        if (cls := MESH_CLASSES.get(m.term.lower())) and found:
            found.add(cls)
    return sorted(found, key=_RANK.__getitem__) or ["none"]


def unresolved_drug_names(studies: list[Study], codes: dict[str, DrugCodes]) -> collections.Counter[str]:
    """Drug names with no RxNorm or NCI Thesaurus code, counted once per study that lists them."""
    counts: collections.Counter[str] = collections.Counter()
    for s in studies:
        names = {norm(p) for i in s.interventions if i.type in DRUG_TYPES
                 for p in split_combination(i.name) if is_specific_drug(p) and norm(p) not in NOT_DRUGS}
        counts.update(n for n in names if not _resolves(n, codes))
    return counts
