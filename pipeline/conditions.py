"""``python -m pipeline conditions``: count every registered trial at each level of the MeSH condition tree.

ClinicalTrials.gov tags trials with MeSH conditions, and the NLM's MeSH service gives the tree they sit in. The counts
are committed (``data/raw/ctgov/condition_tree.json``), so the site build needs no network.
"""

from __future__ import annotations

import argparse
import json
import urllib.parse
from collections import Counter
from pathlib import Path
from typing import Callable, Iterable

from pipeline.ctgov import CtgovClient, urllib_get
from pipeline.fetch import DEFAULT_OUT
from pipeline.models import ConditionNode, ConditionTree

FILE_NAME = "condition_tree.json"
SPARQL = "https://id.nlm.nih.gov/mesh/sparql"
# The edition ClinicalTrials.gov tags with. NLM's default is its newest edition, whose tree can differ: 2027 moves
# Alzheimer's disease, ADHD and autism out of Mental Disorders.
MESH_EDITION = 2026
# The branches the registry's own condition tree covers: diseases (C) and mental disorders (F03).
BRANCHES = [*(f"C{n:02d}" for n in range(1, 27)), "F03"]
PAGE = 1000  # the most rows the MeSH service returns at once

Get = Callable[[str], bytes]
MeshRow = tuple[str, str, str]  # tree number, descriptor id, label


def fetch_mesh(get: Get = urllib_get, edition: int = MESH_EDITION, branches: Iterable[str] = BRANCHES) -> list[MeshRow]:
    """Every position in the given branches of one MeSH edition."""
    rows: list[MeshRow] = []
    for branch in branches:
        query = f"""PREFIX meshv: <http://id.nlm.nih.gov/mesh/vocab#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?t ?d ?l FROM <http://id.nlm.nih.gov/mesh/{edition}> WHERE {{
  ?d meshv:treeNumber ?t . ?d rdfs:label ?l . FILTER(LANG(?l) = "en")
  FILTER(STRSTARTS(STRAFTER(STR(?t), "mesh/{edition}/"), "{branch}"))
}} ORDER BY ?t"""
        offset = 0
        while True:
            params = {"query": query, "format": "JSON", "limit": PAGE, "offset": offset}
            found = json.loads(get(f"{SPARQL}?{urllib.parse.urlencode(params)}"))["results"]["bindings"]
            rows += [(r["t"]["value"].rsplit("/", 1)[-1], r["d"]["value"].rsplit("/", 1)[-1], r["l"]["value"]) for r in found]
            if len(found) < PAGE:
                break
            offset += PAGE
    return rows


def _with_parents(tree: str) -> list[str]:
    parts = tree.split(".")
    return [".".join(parts[:i]) for i in range(1, len(parts) + 1)]


def count_tree(trials: Iterable[list[str]], mesh: list[MeshRow], data_timestamp: str | None,
               edition: int = MESH_EDITION) -> ConditionTree:
    """Count distinct trials at every position, given each trial's MeSH condition ids."""
    under: dict[str, set[str]] = {}  # a descriptor's positions, with everything above them
    for tree, descriptor, _ in mesh:
        under.setdefault(descriptor, set()).update(_with_parents(tree))
    counts: Counter[str] = Counter()
    direct: Counter[str] = Counter()
    total = untagged = outside = 0
    for ids in trials:
        total += 1
        if not ids:
            untagged += 1
            continue
        places = set().union(*(under.get(i, ()) for i in ids))
        if not places:
            outside += 1
            continue
        counts.update(places)
        direct.update(places - {p.rsplit(".", 1)[0] for p in places if "." in p})
    nodes = [ConditionNode(tree=t, id=d, label=label, trials=counts[t], direct=direct[t])
             for t, d, label in sorted(mesh) if counts[t]]
    return ConditionTree(data_timestamp=data_timestamp, mesh_edition=edition, total=total, untagged=untagged,
                         outside=outside, nodes=nodes)


def write_tree(tree: ConditionTree, path: Path) -> None:
    """One node per line, so a refresh gives a readable diff."""
    head = tree.model_dump(exclude={"nodes"})
    nodes = ",\n".join(json.dumps(n.model_dump(), ensure_ascii=False, separators=(",", ":")) for n in tree.nodes)
    path.write_text(json.dumps(head)[:-1] + ', "nodes": [\n' + nodes + "\n]}\n")


def load_tree(raw: Path) -> ConditionTree:
    return ConditionTree.model_validate_json((raw / FILE_NAME).read_text())


def condition_ids(study: dict) -> list[str]:
    meshes = study.get("derivedSection", {}).get("conditionBrowseModule", {}).get("meshes", [])
    return [m["id"] for m in meshes]


def run_conditions(out_dir: Path = DEFAULT_OUT, client: CtgovClient | None = None, get: Get = urllib_get) -> ConditionTree:
    client = client or CtgovClient()
    timestamp = client.version().get("dataTimestamp")
    mesh = fetch_mesh(get)
    tree = count_tree(map(condition_ids, client.search(None, ["NCTId", "ConditionMeshId"])), mesh, timestamp)
    write_tree(tree, out_dir / FILE_NAME)
    return tree


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)


def run(args: argparse.Namespace) -> int:
    tree = run_conditions(args.out)
    print(f"{tree.total} trials; {tree.untagged} without a condition tag; {len(tree.nodes)} places in the tree")
    return 0
