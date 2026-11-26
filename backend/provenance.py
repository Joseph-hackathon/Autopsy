"""
Data provenance for Autopsy 3.0.

Every value that reaches a score, a chart or a report carries a source status so
the UI can show where it came from, and so non-observed values never silently
feed a forensic verdict.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

LIVE_DATA = "LIVE_DATA"                # retrieved from a live source in this request
ONCHAIN_VERIFIED = "ONCHAIN_VERIFIED"  # backed by an on-chain / contract-level source
HISTORICAL_DATA = "HISTORICAL_DATA"    # read from Autopsy's stored snapshots
CURATED_RECORD = "CURATED_RECORD"      # hand-maintained, source-linked record (e.g. shutdown notice)
ESTIMATED = "ESTIMATED"                # model output derived from other inputs; never used in verdicts
SIMULATED_DATA = "SIMULATED_DATA"      # demo/test values; never used in verdicts
DATA_UNAVAILABLE = "DATA_UNAVAILABLE"  # source could not be reached or has no data

# Statuses allowed to influence scores and diagnoses.
VERDICT_ELIGIBLE = {LIVE_DATA, ONCHAIN_VERIFIED, HISTORICAL_DATA, CURATED_RECORD}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def datum(value: Any, status: str, source: str, *, observed_at: Optional[str] = None,
          method: Optional[str] = None, url: Optional[str] = None) -> Dict[str, Any]:
    """A single provenance-tagged value."""
    return {
        "value": value,
        "status": status,
        "source": source,
        "observed_at": observed_at,
        "collected_at": now_iso(),
        "method": method,
        "url": url,
    }


def unavailable(source: str, reason: str) -> Dict[str, Any]:
    d = datum(None, DATA_UNAVAILABLE, source, method=reason)
    d["reason"] = reason
    return d


class ApiTrace:
    """Per-investigation log of upstream API calls, shown in the Methodology tab."""

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def record(self, provider: str, endpoint: str, *, params: Optional[Dict[str, Any]] = None,
               http_status: Optional[int] = None, ok: bool = False, error: Optional[str] = None,
               credits: Optional[int] = None, new_in_3: bool = False, elapsed_ms: Optional[int] = None) -> None:
        self.calls.append({
            "provider": provider,
            "endpoint": endpoint,
            "params": {k: v for k, v in (params or {}).items() if "key" not in k.lower()},
            "http_status": http_status,
            "ok": ok,
            "error": error,
            "credit_count": credits,
            "new_in_3_0": new_in_3,
            "elapsed_ms": elapsed_ms,
            "at": now_iso(),
        })

    def to_list(self) -> List[Dict[str, Any]]:
        return list(self.calls)


def get_with_retry(url: str, *, params=None, timeout: float = 8, retries: int = 1, backoff: float = 1.2):
    """GET with one retry on network errors, 429 or 5xx, so a transient upstream hiccup does not
    drop an organ from the score. Returns the last response, or raises the last exception."""
    import time as _t
    import requests as _rq
    last_exc = None
    for attempt in range(retries + 1):
        try:
            r = _rq.get(url, params=params, timeout=timeout)
            if r.status_code == 429 or r.status_code >= 500:
                if attempt < retries:
                    _t.sleep(backoff * (attempt + 1))
                    continue
            return r
        except Exception as e:  # network error
            last_exc = e
            if attempt < retries:
                _t.sleep(backoff * (attempt + 1))
    raise last_exc
