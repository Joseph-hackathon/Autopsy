"""
Autopsy 3.0 — Feature 2: Liquidity Death and Capital Flight Tracking.

Every investigation stores a timestamped snapshot of the asset's DEX pools.
Changes, drain rate and exhaustion scenarios come only from those stored
observations. With too little history the output says so; it never invents a
trend.

Terminology kept distinct (spec §5 F2):
  observed liquidity change   measured from snapshots
  price-adjusted change       ESTIMATE: removes the mechanical effect of price on pool value
  trading-volume decline      measured
  inferred capital withdrawal an inference, only when the price-adjusted change is negative
"""
import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests

import cmc_pro
import storage
from provenance import (DATA_UNAVAILABLE, ESTIMATED, HISTORICAL_DATA, LIVE_DATA, ApiTrace, get_with_retry, now_iso)

MIN_POINTS_FOR_TREND = 3
MIN_SPAN_HOURS_FOR_TREND = 12


def _dexscreener_pools(contract: str, trace: Optional[ApiTrace]) -> List[Dict[str, Any]]:
    url = f"https://api.dexscreener.com/latest/dex/tokens/{contract}"
    t0 = time.time()
    try:
        res = get_with_retry(url, timeout=8)
        ok = res.status_code == 200
        if trace:
            trace.record("DexScreener", "/latest/dex/tokens/{address}", params={"address": contract},
                         http_status=res.status_code, ok=ok, elapsed_ms=int((time.time() - t0) * 1000))
        if not ok:
            return []
        pools = []
        for p in res.json().get("pairs") or []:
            # Only pools where the asset is the base token, so liquidity is about this asset.
            if (p.get("baseToken") or {}).get("address", "").lower() != contract.lower():
                continue
            tx = p.get("txns") or {}
            vol = p.get("volume") or {}
            pools.append({
                "pair_address": p.get("pairAddress"), "dex": p.get("dexId"), "network": p.get("chainId"),
                "pair": f"{(p.get('baseToken') or {}).get('symbol', '?')}/{(p.get('quoteToken') or {}).get('symbol', '?')}",
                "liquidity_usd": (p.get("liquidity") or {}).get("usd"),
                "volume_24h_usd": vol.get("h24"), "volume_6h_usd": vol.get("h6"), "volume_1h_usd": vol.get("h1"),
                "txns_24h": sum((tx.get("h24") or {}).get(k, 0) or 0 for k in ("buys", "sells")),
                "buys_24h": (tx.get("h24") or {}).get("buys"), "sells_24h": (tx.get("h24") or {}).get("sells"),
                "price_usd": float(p["priceUsd"]) if p.get("priceUsd") else None,
                "price_change_24h": (p.get("priceChange") or {}).get("h24"),
                "created_at": datetime.fromtimestamp(p["pairCreatedAt"] / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                if p.get("pairCreatedAt") else None,
                "url": p.get("url"),
                "source": "DexScreener",
            })
        return pools
    except Exception as e:
        if trace:
            trace.record("DexScreener", "/latest/dex/tokens/{address}", params={"address": contract}, ok=False, error=str(e)[:160])
        return []


def collect_pools(identity: Dict[str, Any], trace: Optional[ApiTrace]) -> Dict[str, Any]:
    contract = identity.get("contract_address")
    if not contract:
        return {"pools": [], "source": None, "status": DATA_UNAVAILABLE,
                "reason": "No token contract address (native coin or unmapped platform); DEX pools cannot be located."}
    # Pools are discovered by contract (DexScreener), then priced by CoinMarketCap's DEX API for those exact
    # pool contracts (/v4/dex/pairs/quotes/latest). CMC figures win wherever CMC indexes the pool.
    pools = [p for p in _dexscreener_pools(contract, trace) if p.get("liquidity_usd") is not None]
    if not pools:
        return {"pools": [], "source": None, "status": DATA_UNAVAILABLE, "reason": "No indexed DEX pools for this contract."}
    cmc_err, matched = None, 0
    if cmc_pro.key_configured():
        by_net: Dict[str, List[str]] = {}
        for p in pools:
            if p.get("network") and p.get("pair_address"):
                by_net.setdefault(p["network"], []).append(p["pair_address"])
        for net, addrs in by_net.items():
            quotes, err = cmc_pro.dex_pair_quotes(net, addrs, trace)
            cmc_err = cmc_err or err
            for p in pools:
                q = quotes.get(str(p.get("pair_address") or "").lower())
                if q and q.get("liquidity_usd") is not None:
                    for k in ("liquidity_usd", "volume_24h_usd", "price_usd", "price_change_24h", "txns_24h", "buys_24h", "sells_24h"):
                        if q.get(k) is not None:
                            p[k] = q[k]
                    p["source"] = "CoinMarketCap DEX API"
                    matched += 1
    pools.sort(key=lambda p: p.get("liquidity_usd") or 0, reverse=True)
    if matched:
        src = "CoinMarketCap DEX API (/v4/dex/pairs/quotes/latest)" + (f"; {len(pools) - matched} pool(s) from DexScreener" if matched < len(pools) else "")
        return {"pools": pools, "source": src, "status": LIVE_DATA, "cmc_matched": matched}
    note = (f"CMC DEX API returned no quotes for these pools ({cmc_err}); used DexScreener." if cmc_err
            else "CMC DEX API does not index these pools yet; used DexScreener." if cmc_pro.key_configured()
            else "No CMC key; used DexScreener.")
    return {"pools": pools, "source": "DexScreener", "status": LIVE_DATA, "note": note}


def _parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _change_vs(history: List[Dict[str, Any]], current: float, now: datetime, hours: float, field: str):
    """Change vs the latest snapshot at least `hours` old."""
    cutoff = now - timedelta(hours=hours)
    older = [h for h in history if _parse(h["t"]) <= cutoff and h.get(field)]
    if not older or not current:
        return None
    base = older[-1]
    return {"baseline_at": base["t"], "baseline": base[field], "current": current,
            "change_pct": round(100 * (current - base[field]) / base[field], 2), "status": HISTORICAL_DATA}


def _drain(history: List[Dict[str, Any]], now: datetime) -> Dict[str, Any]:
    pts = [(_parse(h["t"]), h["liquidity_usd"]) for h in history if h.get("liquidity_usd")]
    pts = [(t, v) for t, v in pts if t >= now - timedelta(days=30)]
    if len(pts) < 2:
        return {"status": "INSUFFICIENT_HISTORY", "points": len(pts),
                "reason": f"{len(pts)} snapshot(s) in the last 30 days. Trends need at least {MIN_POINTS_FOR_TREND} spanning {MIN_SPAN_HOURS_FOR_TREND}h. "
                          "Add the asset to a watchlist to collect more."}
    span_h = (pts[-1][0] - pts[0][0]).total_seconds() / 3600
    if len(pts) < MIN_POINTS_FOR_TREND or span_h < MIN_SPAN_HOURS_FOR_TREND:
        return {"status": "INSUFFICIENT_HISTORY", "points": len(pts), "span_hours": round(span_h, 1),
                "reason": f"{len(pts)} snapshot(s) over {span_h:.1f}h. Trends need at least {MIN_POINTS_FOR_TREND} spanning {MIN_SPAN_HOURS_FOR_TREND}h."}
    # Least-squares slope of ln(liquidity) per day
    xs = [(t - pts[0][0]).total_seconds() / 86400 for t, _ in pts]
    ys = [math.log(v) for _, v in pts]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    k = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
    daily_pct = 100 * (math.exp(k) - 1)
    out = {"status": HISTORICAL_DATA, "points": n, "span_hours": round(span_h, 1),
           "daily_change_pct": round(daily_pct, 3), "method": "Least-squares fit of ln(total pool liquidity) vs time over stored snapshots (<=30d)."}
    # Acceleration: compare the fitted slope of the older half with the newer half of the window.
    if n >= 6:
        def slope(a, b):
            mxa, mya = sum(a) / len(a), sum(b) / len(b)
            d = sum((x - mxa) ** 2 for x in a)
            return sum((x - mxa) * (y - mya) for x, y in zip(a, b)) / d if d else 0.0
        h = n // 2
        k1, k2 = slope(xs[:h], ys[:h]), slope(xs[h:], ys[h:])
        out["acceleration"] = {"older_half_daily_pct": round(100 * (math.exp(k1) - 1), 3),
                               "newer_half_daily_pct": round(100 * (math.exp(k2) - 1), 3),
                               "label": "ACCELERATING CONTRACTION" if k2 < k1 and k2 < 0 else "DECELERATING" if k2 > k1 and k1 < 0 else "STABLE"}
    if k < 0:
        rate = -k
        out["scenarios"] = {
            "conservative": {"assumption": "Observed rate continues", "daily_drain_pct": round(-daily_pct, 3),
                             "days_to_half": round(math.log(2) / rate, 1), "days_to_90pct_loss": round(math.log(10) / rate, 1)},
            "accelerated": {"assumption": "Drain rate doubles", "daily_drain_pct": round(100 * (1 - math.exp(-2 * rate)), 3),
                            "days_to_half": round(math.log(2) / (2 * rate), 1), "days_to_90pct_loss": round(math.log(10) / (2 * rate), 1)},
        }
        out["caveat"] = "Scenario ranges, not predictions. Pool value also moves with price, LP repositioning and protocol mechanics."
    else:
        out["scenarios"] = None
        out["caveat"] = "Observed liquidity is flat or rising over the window; no exhaustion scenario applies."
    return out


def analyze(identity: Dict[str, Any], market_cap: float, price_change_24h: Optional[float],
            trace: Optional[ApiTrace], persist: bool = True) -> Dict[str, Any]:
    cmc_id = int(identity.get("id") or 0)
    found = collect_pools(identity, trace)
    pools = sorted(found["pools"], key=lambda p: p.get("liquidity_usd") or 0, reverse=True)

    if persist and pools:
        try:
            storage.save_pool_snapshots(cmc_id, identity.get("symbol", ""), pools)
        except Exception as e:  # storage must never break an investigation
            found["storage_error"] = str(e)[:160]

    history = []
    try:
        history = storage.liquidity_history(cmc_id)
    except Exception:
        pass

    if not pools:
        return {"status": found["status"], "reason": found.get("reason"), "source": None, "pools": [],
                "history": history, "drain": _drain(history, datetime.now(timezone.utc)), "collected_at": now_iso()}

    total_liq = sum(p.get("liquidity_usd") or 0 for p in pools)
    total_vol = sum(p.get("volume_24h_usd") or 0 for p in pools)
    shares = [(p.get("liquidity_usd") or 0) / total_liq for p in pools] if total_liq else []
    hhi = round(sum(s * s for s in shares) * 10000) if shares else None
    now = datetime.now(timezone.utc)

    vol6 = sum(p.get("volume_6h_usd") or 0 for p in pools if p.get("volume_6h_usd") is not None)
    intraday = None
    if total_vol and any(p.get("volume_6h_usd") is not None for p in pools):
        # Annualised to 24h: >1 means the last 6h traded faster than the 24h average.
        intraday = round((vol6 * 4) / total_vol, 2)

    liq_change_24h = _change_vs(history, total_liq, now, 20, "liquidity_usd")
    liq_change_7d = _change_vs(history, total_liq, now, 24 * 6.5, "liquidity_usd")
    vol_change_7d = _change_vs(history, total_vol, now, 24 * 6.5, "volume_24h_usd")

    price_adjusted = None
    if liq_change_24h and isinstance(price_change_24h, (int, float)):
        # In a 50/50 AMM roughly half the pool value moves 1:1 with the asset price.
        adj = liq_change_24h["change_pct"] - 0.5 * price_change_24h
        price_adjusted = {"change_pct": round(adj, 2), "status": ESTIMATED,
                          "method": "observed 24h liquidity change - 0.5 x 24h price change (50/50 AMM approximation)"}

    inferred = None
    if price_adjusted and price_adjusted["change_pct"] <= -10:
        inferred = {"label": "INFERRED CAPITAL WITHDRAWAL", "relationship": "inferred",
                    "text": f"Pool liquidity fell {price_adjusted['change_pct']:.1f}% beyond what the price move explains; consistent with LP withdrawals."}

    buys = sum(p.get("buys_24h") or 0 for p in pools)
    sells = sum(p.get("sells_24h") or 0 for p in pools)

    return {
        "status": LIVE_DATA, "source": found["source"], "note": found.get("note"), "collected_at": now_iso(),
        "current": {
            "liquidity_usd": round(total_liq, 2), "volume_24h_usd": round(total_vol, 2), "pool_count": len(pools),
            "liquidity_to_mcap_pct": round(100 * total_liq / market_cap, 4) if market_cap else None,
            "top_pool_share_pct": round(100 * shares[0], 1) if shares else None,
            "concentration_hhi": hhi,
            "concentration_label": None if hhi is None else ("CONCENTRATED" if hhi >= 5000 else "MODERATE" if hhi >= 2500 else "DIVERSIFIED"),
            "intraday_volume_ratio": intraday,
            "buys_24h": buys or None, "sells_24h": sells or None,
            "sell_pressure_pct": round(100 * sells / (buys + sells), 1) if (buys + sells) else None,
        },
        "changes": {"liquidity_24h": liq_change_24h, "liquidity_7d": liq_change_7d, "volume_7d": vol_change_7d,
                    "price_adjusted_liquidity_24h": price_adjusted},
        "inferred_capital_withdrawal": inferred,
        "drain": _drain(history, now),
        "history": history[-120:],
        "pools": pools[:15],
        "method": {
            "concentration": "Herfindahl-Hirschman index of pool liquidity shares (0-10000).",
            "intraday_volume_ratio": "4 x last-6h volume / 24h volume. >1 = activity accelerating, <1 = fading.",
            "changes": "Compared with the most recent stored snapshot older than the window.",
        },
    }
