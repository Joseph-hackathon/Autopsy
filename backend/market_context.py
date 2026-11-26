"""
Autopsy 3.0 — Feature 1: Global Market Contagion Analysis.

Separates broad market stress from sector stress and from project-specific
deterioration. Everything here is computed from CoinMarketCap data returned in
this request; when an endpoint is unavailable the affected output is marked
DATA_UNAVAILABLE instead of being filled in.

Correlation is reported as association only. Nothing here asserts causation.
"""
import math
from statistics import median
from typing import Any, Dict, List, Optional

import cmc_pro
from provenance import DATA_UNAVAILABLE, LIVE_DATA, ApiTrace, now_iso

WINDOWS = ["7d", "30d", "90d"]
BENCHMARKS = {1: "BTC", 1027: "ETH"}
# Tags too generic to define a peer group.
GENERIC_TAGS = {"mineable", "pow", "pos", "sha-256", "store-of-value", "state-channel", "coinbase-ventures-portfolio",
                "binance-labs-portfolio", "a16z-portfolio", "pantera-capital-portfolio", "polychain-capital-portfolio",
                "dcg-portfolio", "galaxy-digital-portfolio", "alameda-research-portfolio", "multicoin-capital-portfolio",
                "paradigm-portfolio", "three-arrows-capital-portfolio", "fenbushi-capital-portfolio",
                "binance-launchpool", "binance-listing", "made-in-america", "ethereum-ecosystem", "bnb-chain-ecosystem",
                "solana-ecosystem", "arbitrum-ecosystem", "base-ecosystem", "polygon-ecosystem", "avalanche-ecosystem"}


def _pct(q: Dict[str, Any], w: str) -> Optional[float]:
    v = (q or {}).get(f"percent_change_{w}")
    return float(v) if isinstance(v, (int, float)) else None


def _usd(item: Dict[str, Any]) -> Dict[str, Any]:
    return ((item or {}).get("quote") or {}).get("USD", {}) or {}


def _clip(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _tag_slugs(item: Dict[str, Any]) -> List[str]:
    out = []
    for t in item.get("tags") or []:
        out.append(t.get("slug") if isinstance(t, dict) else str(t))
    return [t for t in out if t]


def _pearson(a: List[float], b: List[float]) -> Optional[float]:
    n = min(len(a), len(b))
    if n < 3:
        return None
    a, b = a[-n:], b[-n:]
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def _log_returns(series: List[Dict[str, Any]]) -> Dict[str, float]:
    out = {}
    for prev, cur in zip(series, series[1:]):
        if prev.get("close") and cur.get("close") and prev["close"] > 0 and cur["close"] > 0:
            out[cur["t"]] = math.log(cur["close"] / prev["close"])
    return out


def global_snapshot(trace: Optional[ApiTrace] = None) -> Dict[str, Any]:
    """Global Market Stress Indicator from global metrics + top-200 breadth."""
    g, g_err = cmc_pro.global_metrics(trace)
    lst, l_err = cmc_pro.listings(trace, limit=200)

    out: Dict[str, Any] = {"collected_at": now_iso(), "status": LIVE_DATA if (g or lst) else DATA_UNAVAILABLE,
                           "errors": {k: v for k, v in {"global_metrics": g_err, "listings": l_err}.items() if v}}
    if g:
        gq = _usd(g)
        out["global"] = {
            "total_market_cap": gq.get("total_market_cap"),
            "total_volume_24h": gq.get("total_volume_24h"),
            "market_cap_change_24h_pct": gq.get("total_market_cap_yesterday_percentage_change"),
            "volume_change_24h_pct": gq.get("total_volume_24h_yesterday_percentage_change"),
            "btc_dominance": g.get("btc_dominance"),
            "btc_dominance_change_24h": g.get("btc_dominance_24h_percentage_change"),
            "eth_dominance": g.get("eth_dominance"),
            "stablecoin_market_cap": g.get("stablecoin_market_cap") or gq.get("stablecoin_market_cap"),
            "defi_market_cap": g.get("defi_market_cap") or gq.get("defi_market_cap"),
            "active_cryptocurrencies": g.get("active_cryptocurrencies"),
            "last_updated": g.get("last_updated"),
            "source": "CMC /v1/global-metrics/quotes/latest",
        }
    if lst:
        stable_tags = {"stablecoin", "usd-stablecoin", "fiat-stablecoin", "asset-backed-stablecoin"}
        universe = [x for x in lst if not (set(_tag_slugs(x)) & stable_tags)]
        breadth = {}
        for w, thr in (("7d", -10.0), ("30d", -20.0), ("90d", -30.0)):
            vals = [v for v in (_pct(_usd(x), w) for x in universe) if v is not None]
            if vals:
                breadth[w] = {"median_change_pct": round(median(vals), 2),
                              "share_down_pct": round(100 * sum(v <= thr for v in vals) / len(vals), 1),
                              "threshold_pct": thr, "assets": len(vals)}
        out["breadth"] = breadth
        out["universe_size"] = len(universe)
        vols = [v for v in ((_usd(x) or {}).get("volume_change_24h") for x in universe) if isinstance(v, (int, float))]
        if vols:
            out["median_volume_change_24h"] = round(median(vols), 2)
        # Ecosystem stress overview: every non-generic tag shared by >= 5 top-200 assets
        tags: Dict[str, List[float]] = {}
        for x in universe:
            v = _pct(_usd(x), "30d")
            if v is None:
                continue
            for t in _tag_slugs(x):
                if t not in GENERIC_TAGS and not t.endswith("-portfolio"):
                    tags.setdefault(t, []).append(v)
        eco = [{"tag": t, "assets": len(v), "median_30d": round(median(v), 2)} for t, v in tags.items() if len(v) >= 5]
        out["ecosystems"] = sorted(eco, key=lambda e: e["median_30d"])[:12]

    # Stress index 0-100 (documented formula, see METHODOLOGY in market_context.METHOD)
    parts = []
    b30 = (out.get("breadth") or {}).get("30d")
    if b30:
        parts.append(("breadth_30d", 0.4, _clip(b30["share_down_pct"])))
        parts.append(("median_30d", 0.3, _clip(-b30["median_change_pct"] * 2)))
    mc24 = (out.get("global") or {}).get("market_cap_change_24h_pct")
    if isinstance(mc24, (int, float)):
        parts.append(("mcap_24h", 0.3, _clip(-mc24 * 10)))
    if parts:
        wsum = sum(w for _, w, _ in parts)
        idx = sum(w * v for _, w, v in parts) / wsum
        out["stress_index"] = {
            "value": round(idx, 1),
            "label": "SEVERE" if idx >= 70 else "ELEVATED" if idx >= 45 else "MODERATE" if idx >= 25 else "CALM",
            "components": [{"name": n, "weight": w, "value": round(v, 1)} for n, w, v in parts],
            "status": LIVE_DATA,
        }
    else:
        out["stress_index"] = {"value": None, "status": DATA_UNAVAILABLE,
                               "reason": "Needs CMC global metrics or listings (CMC_API_KEY)."}
    out["_listings"] = lst or []
    if g or lst:
        try:
            import storage
            storage.save_global_snapshot({k: v for k, v in out.items() if k != "_listings"})
        except Exception:
            pass
    else:
        # Spec 6.4: keep the last valid observation, clearly marked stale, instead of nothing or invented values.
        try:
            import storage
            last = storage.last_global_snapshot()
        except Exception:
            last = None
        if last:
            last.update({"status": "HISTORICAL_DATA", "stale": True, "errors": out["errors"], "_listings": []})
            if last.get("stress_index"):
                last["stress_index"]["status"] = "HISTORICAL_DATA"
            return last
    return out


def analyze(identity: Dict[str, Any], asset_quote: Dict[str, Any], trace: Optional[ApiTrace] = None,
            want_correlation: bool = True) -> Dict[str, Any]:
    cmc_id = int(identity.get("id") or 0)
    snap = global_snapshot(trace)
    listing = snap.pop("_listings", [])

    # Benchmarks (+ the asset itself, for its tags)
    qdata, q_err = cmc_pro.quotes([cmc_id, *BENCHMARKS.keys()], trace)
    qdata = qdata or {}

    def q_for(i):
        v = qdata.get(str(i))
        return v[0] if isinstance(v, list) and v else (v or {})

    asset_item = q_for(cmc_id)
    asset_usd = _usd(asset_item) or asset_quote or {}

    benchmarks = []
    for bid, sym in BENCHMARKS.items():
        u = _usd(q_for(bid))
        if u:
            benchmarks.append({"id": bid, "symbol": sym, **{w: _pct(u, w) for w in WINDOWS}, "status": LIVE_DATA})
    market_median = {w: (snap.get("breadth", {}).get(w) or {}).get("median_change_pct") for w in WINDOWS}
    stale = bool(snap.get("stale"))
    if any(v is not None for v in market_median.values()):
        benchmarks.append({"id": None, "symbol": "TOP-200 MEDIAN", **market_median,
                           "status": "HISTORICAL_DATA" if stale else LIVE_DATA, "stale_since": snap.get("stale_since")})

    # Sector / ecosystem peers: the most specific asset tag shared by >= 3 listed assets
    sector = None
    asset_tags = [t for t in _tag_slugs(asset_item) if t not in GENERIC_TAGS]
    if listing and asset_tags:
        best = None
        for t in asset_tags:
            peers = [x for x in listing if t in _tag_slugs(x) and x.get("id") != cmc_id]
            if len(peers) >= 3 and (best is None or len(peers) < len(best[1])):
                best = (t, peers)
        if best:
            t, peers = best
            sector = {"tag": t, "peer_count": len(peers),
                      "peers": [{"id": p["id"], "symbol": p["symbol"], **{w: _pct(_usd(p), w) for w in WINDOWS}}
                                for p in peers[:12]],
                      **{f"median_{w}": round(median([v for v in (_pct(_usd(p), w) for p in peers) if v is not None] or [0]), 2)
                         for w in WINDOWS},
                      "status": LIVE_DATA}

    # Relative performance and attribution per window
    relative = []
    for w in WINDOWS:
        a = _pct(asset_usd, w)
        row = {"window": w, "asset": a}
        for b in benchmarks:
            if a is not None and b.get(w) is not None:
                row[f"vs_{b['symbol']}"] = round(a - b[w], 2)
        if sector and a is not None:
            row["vs_SECTOR"] = round(a - sector[f"median_{w}"], 2)
        relative.append(row)

    rel_volume = None
    av = asset_usd.get("volume_change_24h")
    mv = snap.get("median_volume_change_24h")
    if isinstance(av, (int, float)) and isinstance(mv, (int, float)):
        rel_volume = {"asset_volume_change_24h": round(av, 2), "market_median_volume_change_24h": mv,
                      "relative_pts": round(av - mv, 2), "status": "LIVE_DATA",
                      "label": "VOLUME DETERIORATING FASTER THAN MARKET" if av - mv <= -25 else "IN LINE WITH MARKET" if abs(av - mv) < 25 else "VOLUME RISING FASTER THAN MARKET"}

    classification = _classify(asset_usd, market_median, sector)
    correlation = _correlation(cmc_id, identity.get("symbol", "ASSET"), asset_usd, benchmarks, sector, trace) \
        if want_correlation else None

    live = any(b.get("status") == LIVE_DATA for b in benchmarks) or (bool(snap.get("global")) and not stale)
    available = live or stale
    status = LIVE_DATA if live else "HISTORICAL_DATA" if stale else DATA_UNAVAILABLE
    if stale and classification.get("status") == LIVE_DATA:
        classification["status"] = "HISTORICAL_DATA"
    return {
        "status": status,
        "stale_since": snap.get("stale_since") if stale else None,
        "reason": None if available else "CoinMarketCap Pro endpoints unavailable: " + (q_err or "; ".join(snap.get("errors", {}).values()) or "no data"),
        "global": snap,
        "benchmarks": benchmarks,
        "sector": sector,
        "relative_performance": relative,
        "relative_volume": rel_volume,
        "classification": classification,
        "correlation": correlation,
        "method": METHOD,
    }


def _classify(asset_usd: Dict[str, Any], market_median: Dict[str, Optional[float]],
              sector: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    w = "30d" if _pct(asset_usd, "30d") is not None else "7d"
    a = _pct(asset_usd, w)
    m = market_median.get(w)
    if a is None or m is None:
        return {"label": "UNDETERMINED", "window": w, "status": DATA_UNAVAILABLE,
                "reason": "Needs the asset's change and the market median for the same window."}
    s = sector.get(f"median_{w}") if sector else None
    excess_mkt = a - m
    excess_sec = (a - s) if s is not None else None
    if a > -10:
        label, text = "NO MATERIAL DECLINE", f"The asset moved {a:+.1f}% over {w}; no material decline to attribute."
    elif m <= -15 and abs(excess_mkt) <= 10:
        label, text = "MARKET-WIDE STRESS", f"The asset's {a:+.1f}% is within 10 pts of the market median ({m:+.1f}%)."
    elif s is not None and (s - m) <= -10 and excess_sec is not None and abs(excess_sec) <= 10:
        label, text = "SECTOR STRESS", f"The '{sector['tag']}' peer median ({s:+.1f}%) lags the market ({m:+.1f}%) and the asset tracks its peers."
    elif excess_mkt <= -15 and (excess_sec is None or excess_sec <= -10):
        label, text = "PROJECT-SPECIFIC DETERIORATION", f"The asset underperformed the market by {excess_mkt:.1f} pts" + \
            (f" and its sector by {excess_sec:.1f} pts" if excess_sec is not None else "") + f" over {w}."
    else:
        label, text = "MIXED", f"Asset {a:+.1f}% vs market {m:+.1f}% over {w}; no single driver dominates."
    market_share = None
    if a < 0 and m < 0:
        market_share = round(_clip(100 * m / a), 1)
    return {"label": label, "window": w, "asset_change": a, "market_median": m, "sector_median": s,
            "excess_vs_market": round(excess_mkt, 2), "excess_vs_sector": round(excess_sec, 2) if excess_sec is not None else None,
            "market_explained_share_pct": market_share, "explanation": text, "status": LIVE_DATA,
            "relationship": "correlated"}


def _correlation(cmc_id, symbol, asset_usd, benchmarks, sector, trace) -> Dict[str, Any]:
    """Pearson correlation of daily log returns (OHLCV). Falls back to a clearly
    labelled return-profile similarity when historical OHLCV is not on the plan."""
    members = [(cmc_id, symbol)] + [(b["id"], b["symbol"]) for b in benchmarks if b.get("id")]
    if sector:
        members += [(p["id"], p["symbol"]) for p in sector["peers"][:3]]

    series = {}
    err = None
    for mid, sym in members:
        rows, e = cmc_pro.ohlcv_daily(mid, 90, trace)
        if e:
            err = e
            break
        series[sym] = _log_returns(rows or [])
    if not err and len(series) >= 2:
        syms = list(series)
        matrix = []
        for a in syms:
            row = []
            for b in syms:
                common = sorted(set(series[a]) & set(series[b]))
                r = _pearson([series[a][d] for d in common], [series[b][d] for d in common])
                row.append(round(r, 3) if r is not None else None)
            matrix.append(row)
        return {"type": "daily_log_return_pearson", "window_days": 90, "symbols": syms, "matrix": matrix,
                "status": LIVE_DATA, "source": "CMC /v2/cryptocurrency/ohlcv/historical",
                "note": "Correlation describes co-movement, not causation."}

    # Fallback: similarity across the 6 percent-change windows the quotes endpoint returns.
    windows = ["1h", "24h", "7d", "30d", "60d", "90d"]
    profiles = {symbol: [_pct(asset_usd, w) for w in windows]}
    for b in benchmarks:
        if b.get("id"):
            profiles[b["symbol"]] = [b.get(w) if w in WINDOWS else None for w in windows]
    profiles = {k: v for k, v in profiles.items() if sum(x is not None for x in v) >= 3}
    syms = list(profiles)
    matrix = []
    for a in syms:
        row = []
        for b in syms:
            pairs = [(x, y) for x, y in zip(profiles[a], profiles[b]) if x is not None and y is not None]
            r = _pearson([p[0] for p in pairs], [p[1] for p in pairs])
            row.append(round(r, 3) if r is not None else None)
        matrix.append(row)
    return {"type": "return_profile_similarity", "symbols": syms, "matrix": matrix,
            "status": LIVE_DATA if len(syms) >= 2 else DATA_UNAVAILABLE,
            "reason": f"Historical OHLCV unavailable ({err}); showing similarity of multi-window returns instead." if err else None,
            "note": "Similarity of a few return windows. Weak evidence; not a time-series correlation and not causation."}


METHOD = {
    "stress_index": "Weighted mean of: share of top-200 non-stablecoin assets down >=20% over 30d (w=0.4), "
                    "-2x the 30d median change clipped to 0-100 (w=0.3), and -10x the 24h total market-cap change "
                    "clipped to 0-100 (w=0.3). Missing components are dropped and weights renormalised.",
    "relative_performance": "Asset percent change minus benchmark percent change for the same window (percentage points).",
    "classification": "30d window. MARKET-WIDE if market median <= -15% and asset within 10 pts of it; SECTOR if the "
                      "peer median lags the market by >= 10 pts and the asset is within 10 pts of peers; PROJECT-SPECIFIC "
                      "if the asset lags the market by >= 15 pts (and its sector by >= 10 pts when known).",
    "sector": "Most specific CMC tag on the asset shared by at least 3 of the top-200 assets; portfolio/VC tags ignored.",
    "limitations": "Percent changes are point-to-point, not drawdowns from peak. Top-200 universe only. Correlation is association, not causation.",
}
