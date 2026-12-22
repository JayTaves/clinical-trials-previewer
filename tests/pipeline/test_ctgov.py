import http.client
import io
import json
import urllib.error
from collections import Counter

import pytest

from pipeline.ctgov import CtgovClient, CtgovError, CtgovNotFound, select_cached_sample


def _page(studies, next_token=None):
    body = {"studies": studies}
    if next_token:
        body["nextPageToken"] = next_token
    return json.dumps(body).encode()


def _study(nct, phases=None, status="COMPLETED"):
    design = {"phases": phases} if phases is not None else {}
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct},
            "statusModule": {"overallStatus": status},
            "designModule": design,
        }
    }


class FakeHttp:
    def __init__(self, responses):
        self.responses = list(responses)
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _http_error(code):
    return urllib.error.HTTPError("https://x", code, "err", {}, io.BytesIO(b""))


def test_search_follows_page_tokens():
    http = FakeHttp([
        _page([_study("NCT1"), _study("NCT2")], next_token="tok2"),
        _page([_study("NCT3")]),
    ])
    client = CtgovClient(http_get=http, sleep=lambda s: None)
    ids = [s["protocolSection"]["identificationModule"]["nctId"] for s in client.search("AREA[X]y", ["NCTId"])]
    assert ids == ["NCT1", "NCT2", "NCT3"]
    assert "pageToken=tok2" in http.urls[1]
    assert "pageSize=1000" in http.urls[0]


def test_retries_then_raises_on_5xx():
    http = FakeHttp([_http_error(503)] * 5)
    client = CtgovClient(http_get=http, sleep=lambda s: None)
    with pytest.raises(CtgovError):
        client.version()
    assert len(http.urls) == 5


def test_retry_recovers_after_429():
    http = FakeHttp([_http_error(429), json.dumps({"dataTimestamp": "2026-12-20T09:00:00"}).encode()])
    client = CtgovClient(http_get=http, sleep=lambda s: None)
    assert client.version()["dataTimestamp"] == "2026-12-20T09:00:00"


def test_404_raises_not_found_without_retry():
    http = FakeHttp([_http_error(404)])
    client = CtgovClient(http_get=http, sleep=lambda s: None)
    with pytest.raises(CtgovNotFound):
        client.study("NCT00000000")
    assert len(http.urls) == 1


def _universe():
    strata = [
        (["PHASE2"], "COMPLETED", 300),
        (["PHASE2"], "RECRUITING", 200),
        (["PHASE1", "PHASE2"], "COMPLETED", 150),
        (["PHASE3"], "TERMINATED", 100),
        (None, "COMPLETED", 60),       # observational: no phase
        (["NA"], "UNKNOWN", 5),
        (["EARLY_PHASE1"], "WITHDRAWN", 1),
    ]
    out, i = [], 0
    for phases, status, count in strata:
        for _ in range(count):
            out.append(_study(f"NCT{i:08d}", phases, status))
            i += 1
    return out


def test_sample_is_stratified_and_reproducible():
    universe = _universe()
    a = select_cached_sample(universe, n=250, seed=7)
    b = select_cached_sample(universe, n=250, seed=7)
    assert a == b
    assert len(a) == len(set(a)) == 250
    by_id = {s["protocolSection"]["identificationModule"]["nctId"]: s for s in universe}
    keys = Counter(
        (tuple(by_id[x]["protocolSection"]["designModule"].get("phases") or ["NONE"]),
         by_id[x]["protocolSection"]["statusModule"]["overallStatus"])
        for x in a
    )
    assert len(keys) == 7  # every stratum represented, including the 1-study one


def test_sample_returns_everything_when_n_exceeds_universe():
    universe = _universe()[:10]
    assert len(select_cached_sample(universe, n=250, seed=1)) == 10


@pytest.mark.parametrize("error", [ConnectionResetError("reset"), http.client.IncompleteRead(b"{"), b"<html>busy</html>"])
def test_dropped_connections_and_unreadable_bodies_are_retried(error):
    http_get = FakeHttp([error, json.dumps({"dataTimestamp": "2026-12-20T09:00:00"}).encode()])
    assert CtgovClient(http_get=http_get, sleep=lambda s: None).version()["dataTimestamp"] == "2026-12-20T09:00:00"


def test_a_429_waits_as_long_as_the_server_asks():
    waits = []
    busy = urllib.error.HTTPError("https://x", 429, "busy", {"Retry-After": "7"}, io.BytesIO(b""))
    client = CtgovClient(http_get=FakeHttp([busy, b"{}"]), sleep=waits.append, min_interval=0)
    client.version()
    assert 7.0 in waits


def test_requests_are_spaced_to_stay_under_the_rate_limit():
    waits = []
    client = CtgovClient(http_get=FakeHttp([b"{}", b"{}"]), sleep=waits.append)
    client.version(); client.version()
    assert waits and waits[-1] > 1.2  # the registry allows about 50 requests a minute

