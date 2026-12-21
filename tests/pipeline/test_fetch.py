import json

from pipeline.ctgov import CtgovClient
from pipeline.fetch import SCLC_FILTER, run_fetch


def _study(nct):
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": f"Trial {nct}"},
            "statusModule": {"overallStatus": "COMPLETED"},
            "designModule": {"phases": ["PHASE2"]},
        }
    }


class RoutingHttp:
    """Answers by URL path so the test doesn't depend on call order."""

    def __init__(self):
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        if "/version" in url:
            return json.dumps({"apiVersion": "2.0.5", "dataTimestamp": "2026-12-20T09:00:00"}).encode()
        if "/studies/" in url:
            nct = url.split("/studies/")[1].split("?")[0]
            return json.dumps({**_study(nct), "hasResults": False}).encode()
        return json.dumps({"studies": [_study("NCT01"), _study("NCT02"), _study("NCT03")]}).encode()


def test_universe_filter_is_mesh_not_query_cond(tmp_path):
    http = RoutingHttp()
    run_fetch(tmp_path, client=CtgovClient(http_get=http, sleep=lambda s: None), n_cached=2, seed=1)
    search_urls = [u for u in http.urls if u.split("?")[0].endswith("/studies")]
    assert search_urls
    assert all("AREA%5BConditionMeshTerm%5D" in u for u in search_urls)
    assert not any("query.cond" in u for u in http.urls)
    assert SCLC_FILTER == 'AREA[ConditionMeshTerm]"Small Cell Lung Carcinoma"'


def test_fetch_writes_universe_studies_and_manifest(tmp_path):
    http = RoutingHttp()
    run_fetch(tmp_path, client=CtgovClient(http_get=http, sleep=lambda s: None), n_cached=2, seed=1)
    universe = json.loads((tmp_path / "universe.json").read_text())
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert len(universe["studies"]) == 3
    assert manifest["dataTimestamp"] == "2026-12-20T09:00:00"
    assert manifest["filter"] == SCLC_FILTER
    assert len(manifest["cached_ids"]) == 2
    for nct in manifest["cached_ids"]:
        assert (tmp_path / "studies" / f"{nct}.json").exists()
    study_urls = [u for u in http.urls if "/studies/NCT" in u]
    assert all("fields=protocolSection%2CderivedSection%2ChasResults" in u for u in study_urls)


def test_fetch_strips_contacts_before_writing(tmp_path):
    class ContactHttp(RoutingHttp):
        def __call__(self, url):
            if "/studies/NCT" in url:
                self.urls.append(url)
                nct = url.split("/studies/")[1].split("?")[0]
                study = _study(nct)
                study["protocolSection"]["contactsLocationsModule"] = {
                    "centralContacts": [{"name": "Desk", "email": "desk@example.org"}]
                }
                return json.dumps(study).encode()
            return super().__call__(url)

    manifest = run_fetch(tmp_path, client=CtgovClient(http_get=ContactHttp(), sleep=lambda s: None), n_cached=2, seed=1)
    for nct in manifest["cached_ids"]:
        assert "desk@example.org" not in (tmp_path / "studies" / f"{nct}.json").read_text()
