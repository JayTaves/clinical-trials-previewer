"""Minimal ClinicalTrials.gov API v2 client (standard library only).

Network access is injected through ``http_get`` so tests never touch the network.
"""

from __future__ import annotations

import http.client
import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from typing import Callable, Iterable, Iterator

BASE_URL = "https://clinicaltrials.gov/api/v2"
USER_AGENT = "clinical-trials-previewer/0.1 (offline data pipeline)"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class CtgovError(RuntimeError):
    """The API could not be reached or kept failing after retries."""


class CtgovNotFound(CtgovError):
    """The requested study does not exist (HTTP 404)."""


def urllib_get(url: str, timeout: float = 60.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


class CtgovClient:
    def __init__(
        self,
        http_get: Callable[[str], bytes] = urllib_get,
        sleep: Callable[[float], None] = time.sleep,
        retries: int = 5,
        min_interval: float = 1.3,  # ClinicalTrials.gov asks for about 50 requests a minute at most
        backoff: float = 2.0,
    ) -> None:
        self._http_get = http_get
        self._sleep = sleep
        self._retries = retries
        self._min_interval = min_interval
        self._backoff = backoff
        self._last_request = 0.0

    def _get_json(self, path: str, params: dict[str, str]) -> dict:
        url = f"{BASE_URL}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        last_error: Exception | None = None
        for attempt in range(self._retries):
            wait = self._min_interval - (time.monotonic() - self._last_request)
            if wait > 0:
                self._sleep(wait)
            self._last_request = time.monotonic()
            retry_after = 0.0
            try:
                return json.loads(self._http_get(url))
            except urllib.error.HTTPError as err:
                if err.code == 404:
                    raise CtgovNotFound(url) from err
                if err.code not in RETRYABLE_STATUS:
                    raise CtgovError(f"HTTP {err.code} for {url}") from err
                last_error = err
                retry_after = _seconds(err.headers.get("Retry-After") if err.headers else None)
            # Network errors (URLError and timeouts are OSErrors), a body cut short, or a body that isn't JSON
            # (an HTML error page): all are usually transient.
            except (OSError, http.client.HTTPException, ValueError) as err:
                last_error = err
            if attempt < self._retries - 1:
                self._sleep(max(retry_after, self._backoff ** attempt))
        raise CtgovError(f"giving up after {self._retries} attempts: {url}") from last_error

    def search(self, filter_advanced: str | None, fields: Iterable[str], page_size: int = 1000) -> Iterator[dict]:
        """Yield every study matching an Essie ``filter.advanced`` expression (all, if None), following page tokens."""
        params = {
            "fields": ",".join(fields),
            "pageSize": str(page_size),
        }
        if filter_advanced is not None:
            params["filter.advanced"] = filter_advanced
        while True:
            page = self._get_json("/studies", params)
            yield from page.get("studies", [])
            token = page.get("nextPageToken")
            if not token:
                return
            params = {**params, "pageToken": token}

    def study(self, nct: str, fields: Iterable[str] = ("protocolSection", "derivedSection", "hasResults")) -> dict:
        return self._get_json(f"/studies/{nct}", {"fields": ",".join(fields)})

    def version(self) -> dict:
        return self._get_json("/version", {})


def _seconds(retry_after: str | None) -> float:
    """A Retry-After header given in seconds; 0 if absent or given as a date."""
    try:
        return float(retry_after) if retry_after else 0.0
    except ValueError:
        return 0.0


def nct_id(study: dict) -> str:
    return study["protocolSection"]["identificationModule"]["nctId"]


def stratum_key(study: dict) -> tuple[str, str]:
    protocol = study.get("protocolSection", {})
    phases = protocol.get("designModule", {}).get("phases") or ["NONE"]
    status = protocol.get("statusModule", {}).get("overallStatus", "NONE")
    return ("+".join(phases), status)


def select_cached_sample(universe: list[dict], n: int, seed: int) -> list[str]:
    """Pick ``n`` study IDs, stratified by (phase, overall status).

    Every stratum gets at least one study (while ``n`` allows), the rest is
    allocated in proportion to stratum size, and the result is reproducible for
    a given seed. Returns IDs sorted for stable diffs.
    """
    if n >= len(universe):
        return sorted(nct_id(s) for s in universe)

    rng = random.Random(seed)
    strata: dict[tuple[str, str], list[str]] = defaultdict(list)
    for study in universe:
        strata[stratum_key(study)].append(nct_id(study))
    keys = sorted(strata)
    for key in keys:
        strata[key].sort()
        rng.shuffle(strata[key])

    # One per stratum first (largest strata first if there are more strata than slots).
    by_size = sorted(keys, key=lambda k: (-len(strata[k]), k))
    alloc = {k: 0 for k in keys}
    for key in by_size[:n]:
        alloc[key] = 1

    total = len(universe)
    for _ in range(n - sum(alloc.values())):
        # Give the next slot to the stratum furthest below its proportional share.
        open_keys = [k for k in keys if alloc[k] < len(strata[k])]
        best = max(open_keys, key=lambda k: (n * len(strata[k]) / total - alloc[k], k))
        alloc[best] += 1

    return sorted(x for key in keys for x in strata[key][: alloc[key]])
