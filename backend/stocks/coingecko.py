"""
CoinGecko API client for tokenized stocks: coin categories, platform addresses, on-chain DEX data and price history.

Key handling (all optional, read from the environment, never logged):
  COINGECKO_API_KEY   a CoinGecko API key
  COINGECKO_API_PLAN  "pro" (paid plans) or "demo"; when unset, the plan is detected from the key on first use
With no key, the public CoinGecko API is used, and on-chain data comes from GeckoTerminal, CoinGecko's public
on-chain API (same data and response shape as the /onchain endpoints).
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, Iterable, List, Optional

import requests

_cache: Dict[str, Any] = {}
DEX_NAMES = {"raydium": "Raydium", "raydium-clmm": "Raydium CLMM", "raydium-cp": "Raydium CPMM", "orca": "Orca",
             "meteora": "Meteora DLMM", "meteora-damm-v2": "Meteora DAMM v2", "meteora-damm": "Meteora DAMM",
             "pumpswap": "PumpSwap", "aerodrome-slipstream": "Aerodrome Slipstream", "aerodrome-base": "Aerodrome",
             "uniswap-v3-base": "Uniswap v3", "uniswap-v4-base": "Uniswap v4"}
UA ={"Accept": "application/json", "User-Agent": "stock-autopsy/1.0"}


def _detect(key: str) -> str:
    """Which server accepts this key: "pro", "demo", or "" (neither). Checked once per process with /ping."""
    if "detected" not in _cache:
        found = ""
        for plan, url, header in (("pro", "https://pro-api.coingecko.com/api/v3/ping", "x-cg-pro-api-key"),
                                  ("demo", "https://api.coingecko.com/api/v3/ping", "x-cg-demo-api-key")):
            try:
                if requests.get(url, headers={**UA, header: key}, timeout=8).status_code == 200:
                    found = plan
                    break
            except requests.RequestException:
                continue
        _cache["detected"] = found
    return _cache["detected"]


def _plan() -> Dict[str, Any]:
    key = (os.getenv("COINGECKO_API_KEY") or "").strip()
    plan = (os.getenv("COINGECKO_API_PLAN") or "").strip().lower()
    if key and plan not in ("pro", "demo"):
        plan = _detect(key)
        if not plan:  # the key is not accepted anywhere: use the public API rather than fail every call
            key = ""
    if key and plan == "demo":
        root = "https://api.coingecko.com/api/v3"
        return {"rest": root, "onchain": root + "/onchain", "headers": {**UA, "x-cg-demo-api-key": key}, "label": "CoinGecko API (Demo)"}
    if key:
        root = "https://pro-api.coingecko.com/api/v3"
        return {"rest": root, "onchain": root + "/onchain", "headers": {**UA, "x-cg-pro-api-key": key}, "label": "CoinGecko API (Pro)"}
    return {"rest": "https://api.coingecko.com/api/v3", "onchain": "https://api.geckoterminal.com/api/v2",
            "headers": UA, "label": "CoinGecko public API"}


def source() -> str:
    return _plan()["label"]


def _get(kind: str, path: str, params: Optional[Dict[str, Any]] = None, ttl: int = 300) -> Any:
    p = _plan()
    url = p[kind] + path
    key = url + "?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    last = None
    tries = 3 if keyed() else 2  # keyless limits reset per minute: waiting long would only stall the request
    for attempt in range(tries):
        r = requests.get(url, params=params, headers=p["headers"], timeout=15)
        if r.status_code == 429:  # rate limited: back off briefly, then retry
            last = r
            if attempt < tries - 1:
                time.sleep(1.0 * (attempt + 1))
            continue
        r.raise_for_status()
        body = r.json()
        _cache[key] = (time.time(), body)
        return body
    if hit:  # serve the last good answer rather than nothing
        return hit[1]
    last.raise_for_status()


def category_coins(category: str, pages: int = 4) -> List[Dict[str, Any]]:
    """Every coin in a CoinGecko category with its market data (price, market cap, 24h volume, image)."""
    out: List[Dict[str, Any]] = []
    for page in range(1, pages + 1):
        rows = _get("rest", "/coins/markets", {"vs_currency": "usd", "category": category, "per_page": 250, "page": page}, ttl=900)
        out += rows or []
        if not rows or len(rows) < 250:
            break
    return out


def platforms() -> Dict[str, Dict[str, str]]:
    """{coin_id: {platform: contract_or_mint}} for every coin CoinGecko lists."""
    rows = _get("rest", "/coins/list", {"include_platform": "true"}, ttl=6 * 3600)
    return {r["id"]: (r.get("platforms") or {}) for r in rows or []}


def _num(v: Any) -> Optional[float]:
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def keyed() -> bool:
    return _plan()["label"] != "CoinGecko public API"


# The keyless on-chain API allows only a few requests a minute, so without a key only the first batches are read.
PUBLIC_ONCHAIN_BATCHES = 4


def onchain_tokens(network: str, addresses: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    """{address_lower: {price_usd, liquidity_usd, volume_24h_usd, market_cap_usd}} from CoinGecko on-chain data,
    30 addresses per request, in the order given (most important first). Unknown addresses are simply absent."""
    addrs = list(dict.fromkeys(a for a in addresses if a))
    chunks = [addrs[i:i + 30] for i in range(0, len(addrs), 30)]
    if not keyed():
        chunks = chunks[:PUBLIC_ONCHAIN_BATCHES]

    def one(chunk: List[str]) -> List[Dict[str, Any]]:
        try:
            return (_get("onchain", f"/networks/{network}/tokens/multi/{','.join(chunk)}", ttl=180) or {}).get("data") or []
        except Exception:
            return []

    out: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=4 if keyed() else 1) as ex:
        for rows in ex.map(one, chunks):
            for row in rows:
                a = row.get("attributes") or {}
                out[str(a.get("address") or "").lower()] = {
                    "price_usd": _num(a.get("price_usd")),
                    "liquidity_usd": _num(a.get("total_reserve_in_usd")),
                    "volume_24h_usd": _num((a.get("volume_usd") or {}).get("h24")),
                    "market_cap_usd": _num(a.get("market_cap_usd")),
                }
    return out


def token_pools(network: str, address: str, limit: int = 6) -> List[Dict[str, Any]]:
    """The deepest DEX pools for one token: venue, pair, liquidity, 24h volume, price."""
    try:
        rows = (_get("onchain", f"/networks/{network}/tokens/{address}/pools", {"page": 1}, ttl=300) or {}).get("data") or []
    except Exception:
        return []
    pools = []
    for p in rows:
        a = p.get("attributes") or {}
        rel = p.get("relationships") or {}
        dex = ((rel.get("dex") or {}).get("data") or {}).get("id") or ""
        # our token can sit on either side of the pair
        is_base = str(((rel.get("base_token") or {}).get("data") or {}).get("id") or "").lower().endswith(address.lower())
        pools.append({"pair": a.get("name"), "dex": DEX_NAMES.get(dex, dex.replace("-", " ").title()),
                      "address": a.get("address"), "liquidity_usd": _num(a.get("reserve_in_usd")),
                      "volume_24h_usd": _num((a.get("volume_usd") or {}).get("h24")),
                      "price_usd": _num(a.get("base_token_price_usd" if is_base else "quote_token_price_usd"))})
    pools.sort(key=lambda x: -(x["liquidity_usd"] or 0))
    return pools[:limit]


def pool_ohlcv(network: str, pool: str, token: str, hours: int = 720) -> List[List[float]]:
    """[[epoch_ms, usd], ...] hourly closes of one token in one DEX pool (CoinGecko on-chain OHLCV), oldest first."""
    try:
        body = _get("onchain", f"/networks/{network}/pools/{pool}/ohlcv/hour",
                    {"limit": min(hours, 1000), "currency": "usd", "token": token}, ttl=1800) or {}
    except Exception:
        return []
    rows = (((body.get("data") or {}).get("attributes") or {}).get("ohlcv_list")) or []
    return sorted([[r[0] * 1000, r[4]] for r in rows if r and r[4]], key=lambda r: r[0])


def market_chart(coin_id: str, days: int = 30) -> List[List[float]]:
    """[[epoch_ms, usd], ...] price history (hourly for 2-90 days)."""
    try:
        return (_get("rest", f"/coins/{coin_id}/market_chart", {"vs_currency": "usd", "days": days}, ttl=1800) or {}).get("prices") or []
    except Exception:
        return []
