"""
CoinMarketCap Pro API client for the Autopsy 3.0 modules.

The pre-existing integration (map / info / quotes) lives in `cmc_api.py`.
This module adds the endpoints introduced for 3.0 and records every call in
an ApiTrace so the Methodology tab can show exactly what was requested.

Endpoints new in 3.0:
  /v1/global-metrics/quotes/latest     global market context
  /v1/cryptocurrency/listings/latest   market breadth + sector peers
  /v2/cryptocurrency/ohlcv/historical  daily price/volume series
  /v4/dex/pairs/quotes/latest          live quotes for discovered DEX pools (liquidity tracking)
Existing endpoint, new use:
  /v2/cryptocurrency/quotes/latest     multi-asset benchmark quotes (BTC, ETH, peers)
"""
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests
from dotenv import load_dotenv

from provenance import ApiTrace

load_dotenv()

BASE_URL = "https://pro-api.coinmarketcap.com"
_CACHE: Dict[str, Tuple[float, Any]] = {}

# CMC platform names -> DEX API network slugs
NETWORK_SLUGS = {
    "ethereum": "ethereum", "bnb smart chain (bep20)": "bsc", "bnb smart chain": "bsc", "bsc": "bsc",
    "base": "base", "arbitrum": "arbitrum", "polygon": "polygon", "solana": "solana",
    "optimism": "optimism", "avalanche c-chain": "avalanche", "blast": "blast", "scroll": "scroll",
}


def api_key() -> Optional[str]:
    return os.getenv("CMC_API_KEY") or None


def key_configured() -> bool:
    return bool(api_key())


def network_slug_for(platform: Optional[Dict[str, Any]]) -> Optional[str]:
    if not isinstance(platform, dict):
        return None
    for field in ("name", "slug"):
        v = (platform.get(field) or "").lower()
        if v in NETWORK_SLUGS:
            return NETWORK_SLUGS[v]
        for k, slug in NETWORK_SLUGS.items():
            if k in v:
                return slug
    return None


def _get(path: str, params: Dict[str, Any], trace: Optional[ApiTrace], *, new_in_3: bool,
         ttl: int = 0) -> Tuple[Optional[Any], Optional[str]]:
    """GET a Pro API endpoint. Returns (data, error). Never raises."""
    cache_key = f"{path}?{sorted(params.items())}"
    if ttl and cache_key in _CACHE and time.time() - _CACHE[cache_key][0] < ttl:
        if trace:
            trace.record("CoinMarketCap", path, params=params, ok=True, new_in_3=new_in_3, error="served from cache")
        return _CACHE[cache_key][1], None

    key = api_key()
    if not key:
        if trace:
            trace.record("CoinMarketCap", path, params=params, ok=False, new_in_3=new_in_3, error="CMC_API_KEY not configured")
        return None, "CMC_API_KEY not configured"

    started = time.time()
    try:
        res = requests.get(f"{BASE_URL}{path}", params=params, timeout=12,
                           headers={"Accept": "application/json", "X-CMC_PRO_API_KEY": key})
        elapsed = int((time.time() - started) * 1000)
        body = res.json() if res.headers.get("content-type", "").startswith("application/json") else {}
        status = body.get("status", {}) if isinstance(body, dict) else {}
        err = status.get("error_message") if res.status_code != 200 else None
        if trace:
            trace.record("CoinMarketCap", path, params=params, http_status=res.status_code, ok=res.status_code == 200,
                         error=err, credits=status.get("credit_count"), new_in_3=new_in_3, elapsed_ms=elapsed)
        if res.status_code != 200:
            return None, err or f"HTTP {res.status_code}"
        data = body.get("data")
        if ttl:
            _CACHE[cache_key] = (time.time(), data)
        return data, None
    except Exception as e:  # network error, bad JSON
        if trace:
            trace.record("CoinMarketCap", path, params=params, ok=False, error=str(e)[:200], new_in_3=new_in_3)
        return None, str(e)[:200]


def global_metrics(trace: Optional[ApiTrace] = None):
    return _get("/v1/global-metrics/quotes/latest", {"convert": "USD"}, trace, new_in_3=True, ttl=300)


def listings(trace: Optional[ApiTrace] = None, limit: int = 200):
    return _get("/v1/cryptocurrency/listings/latest",
                {"start": 1, "limit": limit, "convert": "USD", "sort": "market_cap", "aux": "tags,platform,cmc_rank,num_market_pairs,date_added"},
                trace, new_in_3=True, ttl=600)


def quotes(ids: List[int], trace: Optional[ApiTrace] = None):
    ids = sorted({int(i) for i in ids if i})
    return _get("/v2/cryptocurrency/quotes/latest",
                {"id": ",".join(str(i) for i in ids), "convert": "USD", "aux": "tags,num_market_pairs,date_added,platform"},
                trace, new_in_3=False, ttl=120)


def ohlcv_daily(cmc_id: int, days: int = 90, trace: Optional[ApiTrace] = None):
    end = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    data, err = _get("/v2/cryptocurrency/ohlcv/historical",
                     {"id": cmc_id, "time_start": start.strftime("%Y-%m-%d"), "time_end": end.strftime("%Y-%m-%d"),
                      "interval": "daily", "convert": "USD"},
                     trace, new_in_3=True, ttl=3600)
    if err or not data:
        return None, err or "no data"
    entry = data.get(str(cmc_id)) if isinstance(data, dict) and str(cmc_id) in data else data
    if isinstance(entry, list):
        entry = entry[0] if entry else {}
    rows = []
    for q in (entry or {}).get("quotes", []):
        usd = (q.get("quote") or {}).get("USD", {})
        rows.append({"t": (q.get("time_open") or usd.get("timestamp") or "")[:10], "close": usd.get("close"),
                     "volume": usd.get("volume"), "market_cap": usd.get("market_cap")})
    return [r for r in rows if r["close"] is not None], None


def dex_pair_quotes(network_slug: str, pair_addresses: List[str], trace: Optional[ApiTrace] = None):
    """Live CMC DEX quotes for specific pool contracts (/v4/dex/pairs/quotes/latest).
    Returns ({pair_address_lower: pool}, error). Unknown pools are skipped, not errors."""
    addrs = [a for a in dict.fromkeys(pair_addresses) if a][:25]
    if not addrs:
        return {}, None
    data, err = _get("/v4/dex/pairs/quotes/latest",
                     {"network_slug": network_slug, "contract_address": ",".join(addrs), "skip_invalid": "true"},
                     trace, new_in_3=True, ttl=120)
    if err:
        return {}, err
    rows = data if isinstance(data, list) else list((data or {}).values()) if isinstance(data, dict) else []
    out = {}
    for p in rows:
        if not isinstance(p, dict) or not p.get("contract_address"):
            continue
        q = p.get("quote") or []
        usd = q[0] if isinstance(q, list) and q else (q if isinstance(q, dict) else {})
        out[str(p["contract_address"]).lower()] = {
            "dex": p.get("dex_slug"), "network": p.get("network_slug") or network_slug,
            "pair": f"{p.get('base_asset_symbol', '?')}/{p.get('quote_asset_symbol', '?')}",
            "liquidity_usd": usd.get("liquidity"), "volume_24h_usd": usd.get("volume_24h"),
            "price_usd": usd.get("price"), "price_change_24h": usd.get("percent_change_price_24h"),
            "txns_24h": p.get("num_transactions_24h"), "buys_24h": p.get("24h_no_of_buys"), "sells_24h": p.get("24h_no_of_sells"),
            "cmc_last_updated": usd.get("last_updated") or p.get("last_updated"),
        }
    return out, None


def dex_spot_pairs(network_slug: str, contract_address: str, trace: Optional[ApiTrace] = None, limit: int = 25):
    data, err = _get("/v4/dex/spot-pairs/latest",
                     {"network_slug": network_slug, "base_asset_contract_address": contract_address,
                      "limit": limit, "sort": "liquidity", "sort_dir": "desc"},
                     trace, new_in_3=True, ttl=120)
    if err:
        return None, err
    pools = []
    for p in data or []:
        q = p.get("quote") or []
        usd = q[0] if isinstance(q, list) and q else (q if isinstance(q, dict) else {})
        pools.append({
            "pair_address": p.get("contract_address"),
            "dex": p.get("dex_slug") or p.get("dex_name"),
            "network": p.get("network_slug") or network_slug,
            "pair": f"{p.get('base_asset_symbol', '?')}/{p.get('quote_asset_symbol', '?')}",
            "liquidity_usd": usd.get("liquidity"),
            "volume_24h_usd": usd.get("volume_24h"),
            "price_usd": usd.get("price"),
            "price_change_24h": usd.get("percent_change_price_24h"),
            "txns_24h": p.get("num_transactions_24h"),
            "created_at": p.get("created_at"),
            "source": "CoinMarketCap DEX API",
        })
    return pools, None
