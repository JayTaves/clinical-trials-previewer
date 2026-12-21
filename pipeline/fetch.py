"""``python -m pipeline fetch``: download the SCLC universe and the cached sample."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from pipeline.ctgov import CtgovClient, select_cached_sample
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
    "LeadSponsorName",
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


def run_fetch(
    out_dir: Path = DEFAULT_OUT,
    client: CtgovClient | None = None,
    n_cached: int = DEFAULT_N_CACHED,
    seed: int = DEFAULT_SEED,
) -> dict:
    client = client or CtgovClient()
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    version = client.version()

    universe = list(client.search(SCLC_FILTER, UNIVERSE_FIELDS))
    _write_json(out_dir / "universe.json", {"filter": SCLC_FILTER, "fields": UNIVERSE_FIELDS, "studies": universe})

    cached_ids = select_cached_sample(universe, n=n_cached, seed=seed)
    studies_dir = out_dir / "studies"
    for nct in cached_ids:
        _write_json(studies_dir / f"{nct}.json", strip_contacts(client.study(nct)))

    manifest = {
        "filter": SCLC_FILTER,
        "fetched_at": fetched_at,
        "apiVersion": version.get("apiVersion"),
        "dataTimestamp": version.get("dataTimestamp"),
        "universe_count": len(universe),
        "sample_seed": seed,
        "cached_ids": cached_ids,
    }
    _write_json(out_dir / "manifest.json", manifest)
    return manifest


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--n-cached", type=int, default=DEFAULT_N_CACHED)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)


def run(args: argparse.Namespace) -> int:
    manifest = run_fetch(args.out, n_cached=args.n_cached, seed=args.seed)
    print(
        f"universe: {manifest['universe_count']} studies; cached: {len(manifest['cached_ids'])}; "
        f"dataTimestamp: {manifest['dataTimestamp']}"
    )
    return 0
