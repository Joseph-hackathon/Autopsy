"""
Autopsy 3.0 scoring engine.

Same three-layer design as 2.0 (eight organs -> structural signals -> failure
type), with one rule added: only verdict-eligible data (live, on-chain,
historical or curated-and-linked) can move a score. An organ without such data
is reported as N/A and dropped from the weighted total, and the verdict carries
a data-coverage figure instead of pretending to know.

The Terminal Death Score is a weighted severity index (0-100). It is NOT a
probability of failure; it has not been statistically calibrated.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from provenance import CURATED_RECORD, DATA_UNAVAILABLE, HISTORICAL_DATA, LIVE_DATA, ONCHAIN_VERIFIED

BASE_WEIGHTS = {"market": 0.15, "liquidity": 0.20, "trading": 0.15, "holders": 0.10, "access": 0.10,
                "security": 0.10, "development": 0.10, "economics": 0.10}


def _clip(x: float) -> float:
    return max(0.0, min(100.0, x))


def _organ(score: Optional[float], status: str, inputs: Dict[str, Any], rule: str) -> Dict[str, Any]:
    return {"score": None if score is None else round(_clip(score)), "status": status if score is not None else DATA_UNAVAILABLE,
            "inputs": inputs, "rule": rule}


def calculate(quote: Dict[str, Any], identity: Dict[str, Any], *, liquidity: Dict[str, Any], security: Dict[str, Any],
              contagion: Dict[str, Any], shutdown: Optional[Dict[str, Any]], defillama: Dict[str, Any],
              cmc_meta: Dict[str, Any]) -> Dict[str, Any]:
    pct = {w: quote.get(f"percent_change_{w}") for w in ("1h", "24h", "7d", "30d", "60d", "90d")}
    p90, p30, p7 = pct["90d"] or 0, pct["30d"] or 0, pct["7d"] or 0
    mcap = quote.get("market_cap") or 0
    vol = quote.get("volume_24h") or 0
    fdv = quote.get("fully_diluted_market_cap") or 0
    is_shutdown = bool(shutdown)
    organs: Dict[str, Dict[str, Any]] = {}

    # 1. Market
    organs["market"] = _organ(abs(p90) if p90 < 0 else 0, LIVE_DATA, {"percent_change_90d": pct["90d"]},
                              "Severity = magnitude of the 90d decline (0 if positive).") if pct["90d"] is not None \
        else _organ(None, DATA_UNAVAILABLE, {}, "Needs the 90d change.")

    # 2. Liquidity
    cur = (liquidity or {}).get("current") or {}
    ratio = cur.get("liquidity_to_mcap_pct")
    if ratio is not None:
        s = 100 if ratio < 0.1 else (5 - ratio) / 5 * 100
        drain = (liquidity.get("drain") or {})
        if drain.get("status") == HISTORICAL_DATA and (drain.get("daily_change_pct") or 0) < -5:
            s = max(s, 85)
        organs["liquidity"] = _organ(s, LIVE_DATA, {"liquidity_usd": cur.get("liquidity_usd"), "liquidity_to_mcap_pct": ratio,
                                                    "pools": cur.get("pool_count"), "source": liquidity.get("source")},
                                     "100 below 0.1% of market cap, falling linearly to 0 at 5%. Floor 85 if stored history shows >5%/day drain.")
    else:
        organs["liquidity"] = _organ(None, DATA_UNAVAILABLE, {"reason": (liquidity or {}).get("reason")}, "Needs DEX pool data.")

    # 3. Trading
    if mcap > 0:
        turnover = 100 * vol / mcap
        s = 100 if vol < 10_000 else 90 if turnover < 0.1 else 60 if turnover < 0.5 else 30 if turnover < 2 else 10
        vchg = ((liquidity or {}).get("changes") or {}).get("volume_7d")
        if vchg and vchg.get("change_pct", 0) < -50:
            s = max(s, 75)
        organs["trading"] = _organ(s, LIVE_DATA, {"volume_24h": vol, "turnover_pct": round(turnover, 3),
                                                  "volume_change_7d_pct": vchg.get("change_pct") if vchg else None},
                                   "Banded on 24h volume / market cap: <0.1% -> 90, <0.5% -> 60, <2% -> 30; <$10k volume -> 100.")
    else:
        organs["trading"] = _organ(None, DATA_UNAVAILABLE, {}, "Needs market cap.")

    # 4. Holders
    hc = (security or {}).get("holder_count")
    top10 = (security or {}).get("top10_holder_pct")
    if hc:
        s = 85 if hc < 500 else 55 if hc < 5_000 else 30 if hc < 50_000 else 10
        if top10 is not None and top10 > 80:
            s = max(s, 80)
        organs["holders"] = _organ(s, ONCHAIN_VERIFIED, {"holder_count": hc, "top10_holder_pct": top10, "source": "GoPlus"},
                                   "Banded on holder count (<500 -> 85, <5k -> 55, <50k -> 30); >=80 if top-10 wallets hold >80%.")
    else:
        organs["holders"] = _organ(None, DATA_UNAVAILABLE, {"reason": (security or {}).get("reason")}, "Needs on-chain holder data.")

    # 5. Access
    nmp = cmc_meta.get("num_market_pairs")
    pools = cur.get("pool_count")
    if nmp is not None:
        s = 100 if nmp == 0 else 80 if nmp < 5 else 50 if nmp < 20 else 25 if nmp < 100 else 5
        organs["access"] = _organ(s, LIVE_DATA, {"cmc_market_pairs": nmp, "dex_pools": pools},
                                  "Banded on CMC market-pair count (0 -> 100, <5 -> 80, <20 -> 50, <100 -> 25).")
    elif pools:
        s = 70 if pools == 1 else 45 if pools < 5 else 20
        organs["access"] = _organ(s, LIVE_DATA, {"dex_pools": pools}, "Banded on DEX pool count (1 -> 70, <5 -> 45, else 20).")
    else:
        organs["access"] = _organ(None, DATA_UNAVAILABLE, {}, "Needs market-pair or pool counts.")
    if is_shutdown:
        a = organs["access"]
        organs["access"] = _organ(max(a["score"] or 0, 88), CURATED_RECORD, {**a["inputs"], "shutdown_record": shutdown.get("url")},
                                  a["rule"] + " Floor 88 for a source-linked shutdown record.")

    # 6. Security
    if (security or {}).get("status") == ONCHAIN_VERIFIED:
        s = 0
        if security.get("honeypot"): s += 50
        if security.get("cannot_sell_all"): s += 30
        if security.get("owner_change_balance"): s += 20
        if security.get("is_mintable"): s += 15
        if (security.get("buy_tax") or 0) > 0.05: s += 15
        if (security.get("sell_tax") or 0) > 0.05: s += 15
        organs["security"] = _organ(s, ONCHAIN_VERIFIED, {k: security.get(k) for k in
                                    ("honeypot", "cannot_sell_all", "owner_change_balance", "is_mintable", "buy_tax", "sell_tax")},
                                    "Sum of flags: honeypot 50, cannot-sell-all 30, owner can change balances 20, mintable 15, buy/sell tax >5% 15 each.")
    else:
        organs["security"] = _organ(None, DATA_UNAVAILABLE, {"reason": (security or {}).get("reason")}, "Needs a contract security scan.")

    # 7. Development / operational status
    if is_shutdown:
        organs["development"] = _organ(98, CURATED_RECORD, {"record": shutdown.get("summary"), "url": shutdown.get("url")},
                                       "98 when a source-linked official shutdown/deprecation record exists.")
    else:
        added = cmc_meta.get("date_added")
        if added:
            try:
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(added.replace("Z", "+00:00"))).days
                s = 90 if age > 365 and p90 < -80 else 60 if age > 180 and p90 < -50 else 15
                organs["development"] = _organ(s, LIVE_DATA, {"listed_days": age, "percent_change_90d": p90},
                                               "Proxy: mature listing (>1y) with >80% 90d decline -> 90; >180d with >50% -> 60.")
            except ValueError:
                organs["development"] = _organ(None, DATA_UNAVAILABLE, {}, "Unparseable listing date.")
        else:
            organs["development"] = _organ(None, DATA_UNAVAILABLE, {}, "Needs CMC listing date or a verified operational record.")

    # 8. Economics (verified TVL only; the old revenue/cost formulas are gone)
    if (defillama or {}).get("available"):
        decay = defillama.get("tvl_exhaustion_rate") or 0
        s = 92 if decay > 0.9 else 75 if decay > 0.7 else 50 if decay > 0.4 else 15
        organs["economics"] = _organ(s, LIVE_DATA, {"tvl_peak_usd": defillama.get("peak_tvl_usd"),
                                                    "tvl_current_usd": defillama.get("current_tvl_usd"),
                                                    "tvl_decline_from_peak": decay, "source": defillama.get("llama_url")},
                                     "Banded on TVL decline from peak (DefiLlama): >90% -> 92, >70% -> 75, >40% -> 50.")
    else:
        organs["economics"] = _organ(None, DATA_UNAVAILABLE, {}, "Needs verified protocol TVL/revenue (DefiLlama).")

    integrity = float(identity.get("identity_confidence", 100) or 100)

    # Weighted total over available organs
    avail = {k: v["score"] for k, v in organs.items() if v["score"] is not None}
    wsum = sum(BASE_WEIGHTS[k] for k in avail)
    coverage = round(wsum / sum(BASE_WEIGHTS.values()), 2)
    total = (sum(BASE_WEIGHTS[k] * avail[k] for k in avail) / wsum) if wsum else 0.0
    total = _clip(total + (100 - integrity) * 0.05)
    if is_shutdown:
        total = max(total, 89.4)

    # Layer 2: structural signals
    if is_shutdown:
        velocity = "Terminal"
    elif pct["30d"] is None or pct["7d"] is None:
        velocity = "Unknown"
    elif p30 >= 0:
        velocity = "Stable"
    else:
        velocity = "Accelerating" if p7 < p30 / 4 else "Decelerating"

    drain = (liquidity or {}).get("drain") or {}
    if drain.get("scenarios"):
        sc = drain["scenarios"]
        half_life = f"{sc['accelerated']['days_to_half']}–{sc['conservative']['days_to_half']} days (scenario range)"
    elif drain.get("status") == HISTORICAL_DATA:
        half_life = "No drain observed"
    else:
        half_life = f"Insufficient history ({drain.get('points', 0)} snapshot{'' if drain.get('points', 0) == 1 else 's'})"

    tvl_ratio = None
    if (defillama or {}).get("available") and defillama.get("peak_tvl_usd"):
        tvl_ratio = round((defillama.get("current_tvl_usd") or 0) / defillama["peak_tvl_usd"], 4)

    structural = {
        "death_velocity": velocity,
        "liquidity_half_life": half_life,
        "activity_survival": f"{100 * tvl_ratio:.2f}% of peak TVL" if tvl_ratio is not None else "Not measured",
        "sustainability": tvl_ratio if tvl_ratio is not None else "UNKNOWN",
        "supply_overhang": round(fdv / mcap, 2) if mcap and fdv else None,
        "funding_efficiency": "Not measured",
    }

    # Layer 3: failure type
    sc = {k: (v["score"] if v["score"] is not None else -1) for k, v in organs.items()}
    ctg = (contagion or {}).get("classification", {}).get("label")
    structural_max = max(sc["liquidity"], sc["holders"], sc["security"], sc["economics"], sc["development"])
    if is_shutdown:
        primary, secondary, ftype = "OFFICIAL PROJECT TERMINATION", "OPERATIONAL WIND-DOWN", "PROTOCOL SUNSET & SHUTDOWN"
    elif sc["security"] >= 80:
        primary, secondary, ftype = "CRITICAL CONTRACT RISK", "HOLDER EXIT BLOCKED", "SECURITY FAILURE"
    elif sc["economics"] >= 75 and sc["market"] >= 60:
        primary, secondary, ftype = "TVL COLLAPSE", "ECONOMIC UNSUSTAINABILITY", "ECONOMIC FAILURE"
    elif sc["liquidity"] >= 80 and sc["trading"] >= 60:
        primary, secondary, ftype = "LIQUIDITY SPIRAL", "SLIPPAGE TRAP", "MARKET FAILURE"
    elif ctg == "MARKET-WIDE STRESS" and structural_max < 70:
        primary, secondary, ftype = "MARKET-WIDE DRAWDOWN", "NO PROJECT-SPECIFIC SIGNAL", "NOT APPLICABLE"
    elif sc["trading"] >= 80 and sc["market"] >= 70 and sc["holders"] in (-1,) + tuple(range(60, 101)):
        primary, secondary, ftype = "PARTICIPATION COLLAPSE", "VOLUME EXHAUSTION", "ADOPTION COLLAPSE"
    elif sc["market"] >= 80 and 0 <= sc["liquidity"] < 40:
        primary, secondary, ftype = "PRICE CAPITULATION", "LIQUIDITY STILL INTACT", "NOT APPLICABLE"
    elif total < 40:
        primary, secondary, ftype = "NO STRUCTURAL FAILURE DETECTED", None, "NOT APPLICABLE"
    elif sc["market"] >= 60:
        primary, secondary, ftype = "PRICE DETERIORATION", "STRUCTURAL CAUSE UNCONFIRMED", "MARKET FAILURE"
    else:
        primary, secondary, ftype = "MIXED STRESS SIGNALS", None, "NOT APPLICABLE"

    if is_shutdown:
        verdict = "CONFIRMED SHUTDOWN"
    elif total > 80:
        verdict = "LIKELY FAILED"
    elif total > 60:
        verdict = "DETERIORATING"
    elif total > 40:
        verdict = "UNDER STRESS"
    else:
        verdict = "HEALTHY"

    confidence = "HIGH" if coverage >= 0.75 else "MEDIUM" if coverage >= 0.5 else "LOW"
    return {
        "organs": organs,
        "vital_scores": {**{k: v["score"] for k, v in organs.items()}, "integrity": round(integrity)},
        "structural_signals": structural,
        "diagnosis": {"primary": primary, "secondary": secondary, "failure_type": ftype, "verdict": verdict,
                      "market_context": ctg, "confidence": confidence},
        "total_score": round(total, 1),
        "risk_level": verdict,
        "data_coverage": coverage,
        "confidence": confidence,
        "method": {
            "weights": BASE_WEIGHTS,
            "total": "Weighted mean of available organs (weights renormalised), plus 0.05 x (100 - identity confidence). "
                     "Floor 89.4 when a source-linked official shutdown record exists.",
            "interpretation": "Severity index, not a probability. Not statistically calibrated.",
        },
    }
