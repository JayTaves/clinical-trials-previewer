"""``python -m pipeline fetch``: download the SCLC universe and the cached sample."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from pipeline.ctgov import CtgovClient, CtgovNotFound, select_cached_sample
from pipeline.privacy import strip_contacts

# Select by MeSH condition term. A free-text `query.cond=small cell lung cancer`
# also matches *non*-small cell lung cancer (9,876 vs 1,217 studies on 2026-12-21).
SCLC_FILTER = 'AREA[ConditionMeshTerm]"Small Cell Lung Carcinoma"'

UNIVERSE_FIELDS = [
    "NCTId",
    "BriefTitle",
    "Phase",
    "OverallStatus",
    "StudyType",
    "EnrollmentCount",
    "EnrollmentType",
    "StartDate",
    "PrimaryCompletionDate",
    "ConditionMeshTerm",
    "InterventionMeshTerm",
    "InterventionType",
]

DEFAULT_OUT = Path("data/raw/ctgov")
DEFAULT_N_CACHED = 250
DEFAULT_SEED = 20261221


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def added_ids(raw: Path) -> list[str]:
    """Studies added to the sample by hand, listed in ``added.json``."""
    added = raw / "added.json"
    return json.loads(added.read_text())["ids"] if added.exists() else []


def cached_ids(raw: Path) -> list[str]:
    """The stratified sample from the manifest, then any studies added by hand."""
    ids = json.loads((raw / "manifest.json").read_text())["cached_ids"]
    return list(dict.fromkeys([*ids, *added_ids(raw)]))


def run_fetch(
    out_dir: Path = DEFAULT_OUT,
    client: CtgovClient | None = None,
    n_cached: int = DEFAULT_N_CACHED,
    seed: int = DEFAULT_SEED,
    cache_all: bool = False,
) -> dict:
    """Download the universe and cache full records: a stratified sample, or with ``cache_all`` every study.

    With ``cache_all``, records already on disk are kept as they are and only missing ones are fetched.
    """
    client = client or CtgovClient()
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    version = client.version()

    # Everything is downloaded before anything is written, so a failure leaves the previous data as it was.
    universe = list(client.search(SCLC_FILTER, UNIVERSE_FIELDS))
    studies_dir = out_dir / "studies"
    if cache_all:
        sample = [r["protocolSection"]["identificationModule"]["nctId"] for r in universe]
    else:
        sample = select_cached_sample(universe, n=n_cached, seed=seed)
    studies: dict[str, dict] = {}
    kept: set[str] = set()
    for nct in dict.fromkeys([*sample, *added_ids(out_dir)]):
        if cache_all and (studies_dir / f"{nct}.json").exists():
            kept.add(nct)
            studies[nct] = {}
            continue
        try:
            studies[nct] = strip_contacts(client.study(nct))
        except CtgovNotFound:
            print(f"{nct}: not found (withdrawn from the registry?); skipped", file=sys.stderr)

    _write_json(out_dir / "universe.json", {"filter": SCLC_FILTER, "fields": UNIVERSE_FIELDS, "studies": universe})
    for stale in set(studies_dir.glob("*.json")) - {studies_dir / f"{n}.json" for n in studies}:
        stale.unlink()
    for nct, study in studies.items():
        if nct not in kept:
            _write_json(studies_dir / f"{nct}.json", study)

    manifest = {
        "filter": SCLC_FILTER,
        "fetched_at": fetched_at,
        "apiVersion": version.get("apiVersion"),
        "dataTimestamp": version.get("dataTimestamp"),
        "universe_count": len(universe),
        "sample_seed": seed,
        "cached_ids": [n for n in sample if n in studies],
    }
    _write_json(out_dir / "manifest.json", manifest)
    return manifest


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--n-cached", type=int, default=DEFAULT_N_CACHED)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--sample", action="store_false", dest="cache_all",
                        help="cache a random sample of --n-cached studies instead of every study (deletes the rest)")
    parser.add_argument("--all", action="store_true", dest="cache_all",
                        help="cache every study in the universe, keeping records already cached (the default)")
    parser.set_defaults(cache_all=True)


def run(args: argparse.Namespace) -> int:
    manifest = run_fetch(args.out, n_cached=args.n_cached, seed=args.seed, cache_all=args.cache_all)
    print(
        f"universe: {manifest['universe_count']} studies; cached: {len(manifest['cached_ids'])}; "
        f"dataTimestamp: {manifest['dataTimestamp']}"
    )
    return 0
