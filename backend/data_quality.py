"""
Autopsy 3.0 — evidence quality (spec §7.3, F3 evidence model).

1. Source conflicts: where two sources report the same quantity and disagree
   beyond a tolerance, both values are kept and the conflict is disclosed.
   Nothing is silently picked.
2. Trace links: every evidence node points to the upstream API call it came
   from (provider, endpoint, HTTP status, time), so a reviewer can trace a
   finding back to the original request.
"""
from typing import Any, Dict, List, Optional

PRICE_TOLERANCE_PCT = 5.0
MIN_POOL_LIQUIDITY_USD = 10_000  # thin pools give noisy prices; ignore them for comparison


def source_conflicts(quote: Dict[str, Any], quote_source: str, liquidity: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Compare the CoinMarketCap price with the price in the deepest DEX pool."""
    out: List[Dict[str, Any]] = []
    cmc_price = quote.get("price")
    pools = [p for p in (liquidity or {}).get("pools") or []
             if p.get("price_usd") and (p.get("liquidity_usd") or 0) >= MIN_POOL_LIQUIDITY_USD]
    if not cmc_price or not pools:
        return out
    deepest = max(pools, key=lambda p: p.get("liquidity_usd") or 0)
    dex_price = float(deepest["price_usd"])
    diff = abs(dex_price - cmc_price) / cmc_price * 100
    if diff > PRICE_TOLERANCE_PCT:
        out.append({
            "metric": "price_usd",
            "values": [{"source": quote_source, "value": cmc_price},
                       {"source": f"{deepest.get('source', 'DEX')} · {deepest.get('pair')} on {deepest.get('dex')}", "value": dex_price,
                        "url": deepest.get("url")}],
            "diff_pct": round(diff, 2),
            "tolerance_pct": PRICE_TOLERANCE_PCT,
            "note": "Both values are kept. Aggregated CEX+DEX prices and a single pool's price can legitimately differ; "
                    "a large gap can also indicate a thin, stale or manipulated pool.",
        })
    return out


def _match(source: str) -> Optional[str]:
    s = (source or "").lower()
    if "dexscreener" in s:
        return "DexScreener"
    if "goplus" in s:
        return "GoPlus Security"
    if "defillama" in s:
        return "DefiLlama"
    if "coinmarketcap" in s or "cmc" in s:
        return "CoinMarketCap"
    return None


def link_trace(nodes: List[Dict[str, Any]], trace: List[Dict[str, Any]]) -> None:
    """Attach the originating API call to each evidence node (in place)."""
    for n in nodes:
        provider = _match(n.get("source"))
        if not provider:
            continue
        src = (n.get("source") or "").lower()
        calls = [(i, c) for i, c in enumerate(trace) if c.get("provider") == provider]
        if provider == "CoinMarketCap":
            if "global" in src or "listings" in src:
                pref = [x for x in calls if "global-metrics" in x[1]["endpoint"] or "listings" in x[1]["endpoint"]]
            elif "public asset page" in src:
                pref = [x for x in calls if "public asset page" in x[1]["endpoint"]]
            else:
                pref = [x for x in calls if "quotes/latest" in x[1]["endpoint"] and x[1].get("ok")]
            calls = pref or calls
        ok = [x for x in calls if x[1].get("ok")]
        pick = (ok or calls)[0] if (ok or calls) else None
        if pick:
            i, c = pick
            n["trace"] = {"index": i, "provider": c["provider"], "endpoint": c["endpoint"],
                          "http_status": c.get("http_status"), "ok": c.get("ok"), "at": c.get("at")}
