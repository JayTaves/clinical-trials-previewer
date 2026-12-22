"""Drug names -> standard ids, so we never hand-write an entry per drug.

Approved drugs resolve in RxNorm (NLM's RxNav, free, no key) and get their ATC class from RxClass;
investigational ones that RxNorm lacks fall back to the NCI Thesaurus (EVS API). Results are cached in
config/drug_codes.json and committed, so the site build needs no network. A name that resolves nowhere
is kept with empty codes and listed for review.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Callable

from pipeline.ctgov import urllib_get
from pipeline.models import Model

DRUG_CODES_PATH = Path(__file__).parent / "config" / "drug_codes.json"
RXNAV = "https://rxnav.nlm.nih.gov/REST"
EVS = "https://api-evsrest.nci.nih.gov/api/v1"
Get = Callable[[str], bytes]


class DrugCodes(Model):
    name: str
    rxcui: str | None = None
    ncit: str | None = None
    atc: list[str] = []
    atc_names: list[str] = []


def norm(text: str) -> str:
    """Lowercase, trimmed, single-spaced: the shared form for drug names, keywords and sponsors."""
    return re.sub(r"\s+", " ", text.strip().lower())


def drug_key(name: str, other_names: list[str], codes: dict[str, DrugCodes]) -> str:
    """A stable key for one drug: its NCI Thesaurus code, else its RxNorm id, else the normalized name.

    The NCI code comes first because NCI files a drug's generic, brand and code names under one concept
    (pembrolizumab, Keytruda and MK-3475 are all C106432), while RxNorm gives each brand its own id. All the
    intervention's names are tried, so "AMG 757" with other name tarlatamab gets tarlatamab's key, and an
    RxNorm id that another name pairs with an NCI code takes that code.
    """
    found = [c for n in [name, *other_names] if (c := codes.get(norm(n)))]
    for c in found:
        if c.ncit:
            return f"drug:ncit:{c.ncit}"
    paired = {c.rxcui: c.ncit for c in codes.values() if c.rxcui and c.ncit}
    for c in found:
        if c.rxcui:
            return f"drug:ncit:{paired[c.rxcui]}" if c.rxcui in paired else f"drug:rxcui:{c.rxcui}"
    return f"drug:name:{norm(name)}"


def _json(get: Get, url: str) -> dict:
    return json.loads(get(url))


def resolve(name: str, get: Get = urllib_get) -> DrugCodes:
    name = name.strip().lower()
    q = urllib.parse.quote(name)
    codes = DrugCodes(name=name)
    ids = _json(get, f"{RXNAV}/rxcui.json?name={q}&search=2").get("idGroup", {}).get("rxnormId") or []
    if ids:
        codes.rxcui = ids[0]
        info = _json(get, f"{RXNAV}/rxclass/class/byRxcui.json?rxcui={codes.rxcui}&relaSource=ATC")
        classes = {(c["rxclassMinConceptItem"]["classId"], c["rxclassMinConceptItem"]["className"])
                   for c in info.get("rxclassDrugInfoList", {}).get("rxclassDrugInfo", [])}
        codes.atc = [i for i, _ in sorted(classes)]
        codes.atc_names = [n for _, n in sorted(classes)]
    found = _json(get, f"{EVS}/concept/ncit/search?term={q}&type=match&pageSize=1").get("concepts", [])
    if found:
        codes.ncit = found[0]["code"]
    return codes


def load_drug_codes(path: Path = DRUG_CODES_PATH) -> dict[str, DrugCodes]:
    if not path.exists():
        return {}
    return {k: DrugCodes.model_validate(v) for k, v in json.loads(path.read_text()).items()}


def update_drug_codes(names: list[str], path: Path = DRUG_CODES_PATH, get: Get = urllib_get) -> list[str]:
    """Resolve names not yet cached; returns the ones that resolved nowhere.

    A lookup that fails on the network is skipped, not cached, so the next run asks again.
    """
    cache = load_drug_codes(path)
    for name in sorted({n.strip().lower() for n in names if n.strip()}):
        if name not in cache:
            try:
                cache[name] = resolve(name, get)
            except (OSError, ValueError) as error:  # URLError and HTTPError are OSErrors; bad JSON is a ValueError
                print(f"{name}: lookup failed ({error}); will retry next run", file=sys.stderr)
    path.write_text(json.dumps({k: v.model_dump() for k, v in sorted(cache.items())}, indent=1) + "\n")
    return [k for k, v in cache.items() if not (v.rxcui or v.ncit)]


def drug_names(studies) -> list[str]:
    """Every specific drug the studies give, under each of its names (as the site matches them)."""
    from pipeline.aggregate import DRUG_TYPES, is_specific_drug  # aggregate imports this module

    return sorted({norm(n) for s in studies for i in s.interventions
                   if i.type in DRUG_TYPES and is_specific_drug(i.name) for n in [i.name, *i.other_names]})


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--raw", type=Path, default=Path("data/raw/ctgov"))


def run(args: argparse.Namespace) -> int:
    """Look up the cached studies' drugs not yet in drug_codes.json (free NLM and NCI APIs), then save it."""
    from pipeline.fetch import cached_ids
    from pipeline.normalize import normalize

    studies = [normalize(json.loads((args.raw / "studies" / f"{n}.json").read_text())) for n in cached_ids(args.raw)]
    names = drug_names(studies)
    before = len(load_drug_codes())
    unresolved = update_drug_codes(names)
    print(f"{len(names)} drug names; {len(load_drug_codes()) - before} looked up; {len(unresolved)} resolve nowhere")
    return 0
