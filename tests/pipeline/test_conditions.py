import json
import urllib.parse

from pipeline import conditions
from pipeline.conditions import FILE_NAME, count_tree, fetch_mesh, load_tree, run_conditions
from pipeline.ctgov import CtgovClient

# Lung cancer sits in two branches, as it does in MeSH; here small cell is only in the first.
MESH = [
    ("C04", "D1", "Neoplasms"), ("C04.1", "D2", "Lung Neoplasms"), ("C04.1.1", "D3", "Small Cell Lung Carcinoma"),
    ("C04.2", "D4", "Skin Neoplasms"), ("C08", "D5", "Respiratory Tract Diseases"), ("C08.1", "D2", "Lung Neoplasms"),
]


def _bindings(rows):
    base = "http://id.nlm.nih.gov/mesh/2026/"
    return json.dumps({"results": {"bindings": [
        {"t": {"value": base + t}, "d": {"value": base + d}, "l": {"value": label}} for t, d, label in rows]}}).encode()


def test_counts_each_trial_once_per_place_and_in_every_branch():
    tree = count_tree([["D3"], ["D2", "D3"], ["D2", "D4"], ["D1"], [], ["OTHER"]], MESH, "2026-12-21")
    assert {n.tree: (n.trials, n.direct) for n in tree.nodes} == {
        "C04": (4, 1), "C04.1": (3, 1), "C04.1.1": (2, 2), "C04.2": (1, 1), "C08": (2, 0), "C08.1": (2, 2)}
    assert (tree.total, tree.untagged, tree.outside) == (6, 1, 1)


def test_leaves_out_places_with_no_trials():
    assert [n.tree for n in count_tree([["D4"]], MESH, None).nodes] == ["C04", "C04.2"]


def test_mesh_query_names_the_edition_and_follows_pages(monkeypatch):
    monkeypatch.setattr(conditions, "PAGE", 2)
    pages, urls = [MESH[:2], MESH[2:3]], []

    def get(url):
        urls.append(urllib.parse.parse_qs(urllib.parse.urlparse(url).query))
        return _bindings(pages.pop(0))

    assert fetch_mesh(get, branches=["C04"]) == MESH[:3]
    assert [u["offset"] for u in urls] == [["0"], ["2"]]
    assert "FROM <http://id.nlm.nih.gov/mesh/2026>" in urls[0]["query"][0]


def test_run_counts_the_whole_registry_and_the_file_reads_back(tmp_path):
    urls = []

    def ctgov(url):
        urls.append(url)
        if "/version" in url:
            return b'{"dataTimestamp": "2026-12-21T10:00:04"}'
        tagged = {"derivedSection": {"conditionBrowseModule": {"meshes": [{"id": "D3"}]}}}
        return json.dumps({"studies": [tagged, {}]}).encode()

    def mesh(url):
        return _bindings(MESH if "%22C04%22" in url else [])

    tree = run_conditions(tmp_path, CtgovClient(http_get=ctgov, sleep=lambda s: None), mesh)
    assert (tree.total, tree.untagged) == (2, 1)
    assert "filter.advanced" not in urls[-1]
    assert load_tree(tmp_path) == tree
    assert (tmp_path / FILE_NAME).read_text().count("\n") == len(tree.nodes) + 2
