import io
import json
import urllib.error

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


def test_a_failed_fetch_leaves_the_previous_data_alone(tmp_path):
    import pytest
    from pipeline.ctgov import CtgovError

    run_fetch(tmp_path, client=CtgovClient(http_get=RoutingHttp(), sleep=lambda s: None), n_cached=2, seed=1)
    before = {p.name: p.read_text() for p in tmp_path.rglob("*.json")}

    class Broken(RoutingHttp):
        def __call__(self, url):
            if "/studies/NCT" in url:
                raise CtgovError("down")
            if url.split("?")[0].endswith("/studies"):  # the registry has changed since the last fetch
                return json.dumps({"studies": [_study(n) for n in ("NCT01", "NCT02", "NCT03", "NCT04")]}).encode()
            return super().__call__(url)

    with pytest.raises(CtgovError):
        run_fetch(tmp_path, client=CtgovClient(http_get=Broken(), sleep=lambda s: None), n_cached=3, seed=1)
    assert {p.name: p.read_text() for p in tmp_path.rglob("*.json")} == before


def test_fetch_refreshes_added_studies_skips_withdrawn_ones_and_removes_stale_files(tmp_path):
    (tmp_path / "studies").mkdir(parents=True)
    (tmp_path / "studies" / "NCT99.json").write_text("{}")  # no longer in the sample
    (tmp_path / "added.json").write_text(json.dumps({"ids": ["NCT50", "NCT404"]}))

    class Http(RoutingHttp):
        def __call__(self, url):
            if "/studies/NCT404" in url:
                raise urllib.error.HTTPError(url, 404, "gone", {}, io.BytesIO(b""))
            return super().__call__(url)

    run_fetch(tmp_path, client=CtgovClient(http_get=Http(), sleep=lambda s: None), n_cached=2, seed=1)
    files = sorted(p.stem for p in (tmp_path / "studies").glob("*.json"))
    assert "NCT50" in files and "NCT99" not in files and "NCT404" not in files and len(files) == 3


def test_cache_all_fetches_only_missing_and_keeps_existing(tmp_path):
    (tmp_path / "studies").mkdir(parents=True)
    sentinel = '{"kept": true}\n'
    (tmp_path / "studies" / "NCT02.json").write_text(sentinel)
    http = RoutingHttp()
    manifest = run_fetch(tmp_path, client=CtgovClient(http_get=http, sleep=lambda s: None), cache_all=True)
    assert manifest["cached_ids"] == ["NCT01", "NCT02", "NCT03"]
    fetched = [u.split("/studies/")[1].split("?")[0] for u in http.urls if "/studies/" in u]
    assert fetched == ["NCT01", "NCT03"]
    assert (tmp_path / "studies" / "NCT02.json").read_text() == sentinel


def test_cache_all_skips_withdrawn_study(tmp_path):
    class Http(RoutingHttp):
        def __call__(self, url):
            if "/studies/NCT03" in url:
                raise urllib.error.HTTPError(url, 404, "gone", {}, io.BytesIO(b""))
            return super().__call__(url)

    manifest = run_fetch(tmp_path, client=CtgovClient(http_get=Http(), sleep=lambda s: None), cache_all=True)
    assert manifest["cached_ids"] == ["NCT01", "NCT02"]


def test_plain_fetch_caches_everything_and_sample_is_opt_in():
    # A plain `fetch` must never shrink the site back to a sample and delete the other cached records.
    import argparse

    from pipeline.fetch import configure
    parser = argparse.ArgumentParser()
    configure(parser)
    assert parser.parse_args([]).cache_all is True
    assert parser.parse_args(["--sample"]).cache_all is False
