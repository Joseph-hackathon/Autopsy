"""
On-chain markets for Base tokenized stocks, from the BaseStonk public API (open reads, no key).
https://docs.basestonk.io/integration/api

Coinbase lists every tokenized stock, but most have no DEX pool on Base yet. BaseStonk's pair
registry prices each stock token (Chainlink oracle) and reports the USD liquidity of its pools,
so we can tell which holdings can actually be traded on chain and how deep that market is.
Its token index also counts the community launches that are paired with each stock.

Only reads are used. Nothing here signs, launches or trades.
"""
import time
from typing import Any, Dict, Optional

import requests
from .redact import clean

API = "https://api.basestonk.io/api/launchpad"
SITE = "https://basestonk.io"
HEADERS = {"Accept": "application/json", "User-Agent": "stock-autopsy/1.0"}

# BaseStonk only offers a pair once it has this much market depth on Base (docs: stock-pairs, "Depth").
MIN_DEPTH_USD = 2_500.0
# Our own depth labels for a stock token's pools.
DEEP_USD = 250_000.0

# Stock tokens Bankr trades on Base (its "Base B20 equities"), from Bankr's tokenized-stocks reference:
# https://docs.bankr.bot/features/trading/tokenized-stocks
BANKR_BASE = {"AAPL", "AMZN", "COIN", "CRCL", "GOOGL", "INTC", "META", "MSFT", "MSTR", "NVDA", "SNDK", "SPCX", "TSLA"}

_cache: Dict[str, Any] = {}


def _get(path: str, params: Optional[Dict[str, Any]] = None, ttl: int = 120) -> Any:
    key = path + "?" + "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    r = requests.get(f"{API}{path}", params=params, headers=HEADERS, timeout=10)
    r.raise_for_status()
    body = r.json()
    _cache[key] = (time.time(), body)
    return body


def _depth(liquidity: Optional[float], state: Optional[str]) -> str:
    if state != "ready" or not liquidity or liquidity < MIN_DEPTH_USD:
        return "none"
    return "deep" if liquidity >= DEEP_USD else "thin"


def markets() -> Dict[str, Any]:
    """{contract_address_lower: market} for every stock token BaseStonk prices on Base.
    Returns {"markets": {}, "error": "..."} when the API cannot be reached; callers carry on without it."""
    try:
        body = _get("/pairs/base", ttl=120)
    except Exception as e:
        return {"markets": {}, "error": f"BaseStonk API unavailable: {clean(e, 100)}", "at": None}
    out: Dict[str, Dict[str, Any]] = {}
    for row in body.get("rows") or []:
        addr = str(row.get("address") or "").lower()
        if not addr or "equity" not in (row.get("tags") or []):
            continue
        liq = row.get("liquidityUsd")
        out[addr] = {
            "price_usd": row.get("priceUsd"),
            "pricing": row.get("pricing"),
            "liquidity_usd": round(liq, 2) if isinstance(liq, (int, float)) else None,
            "state": row.get("state"),
            "depth": _depth(liq, row.get("state")),
        }
    at = body.get("at")
    if isinstance(at, (int, float)):  # epoch milliseconds
        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at / 1000))
    return {"markets": out, "error": None, "at": at}


def launch_counts() -> Dict[str, int]:
    """{pair_address_lower: number of BaseStonk launches paired with it} across the Base shelves."""
    try:
        body = _get("/tokens/facets", {"chain": "base"}, ttl=300)
    except Exception:
        return {}
    out: Dict[str, int] = {}
    for shelf in (body.get("shelves") or {}).values():
        for p in shelf.get("pairs") or []:
            a = str(p.get("address") or "").lower()
            if a:
                out[a] = out.get(a, 0) + int(p.get("tokens") or 0)
    return out


def market_for(ticker: str, contract_address: Optional[str], snapshot: Optional[Dict[str, Any]] = None,
               launches: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    """One stock token's on-chain market, in the shape the API returns to the app."""
    snap = snapshot if snapshot is not None else markets()
    m = snap["markets"].get(str(contract_address or "").lower())
    out: Dict[str, Any] = {
        "source": "BaseStonk API",
        "available": m is not None,
        "depth": m["depth"] if m else None,
        "has_dex_market": bool(m and m["depth"] != "none"),
        "liquidity_usd": m["liquidity_usd"] if m else None,
        "oracle_price_usd": m["price_usd"] if m and m["pricing"] == "oracle" else None,
        "bankr": ticker.upper() in BANKR_BASE,
    }
    if launches is not None:
        out["paired_launches"] = launches.get(str(contract_address or "").lower(), 0)
    if snap.get("error"):
        out["error"] = snap["error"]
    return out


def bankr_prompt(action: str, ticker: str, usd: float) -> str:
    """The instruction a user can give their own Bankr agent. The c-suffixed symbol pins the Base token."""
    verb = "buy" if action.upper() == "BUY" else "sell"
    return f"{verb} ${usd:,.2f} of {ticker.upper()}c on base"
