"""
Custom stock index construction over tokenized stocks on Base (Coinbase) or Solana (xStocks and Ondo).

Steps: eligibility screen -> factor scoring by risk profile -> selection ->
weighting -> capped water-filling (stock and sector caps) -> cash reserve ->
validation report -> in-sample backtest vs SPY -> per-holding forensic flags.
"""
import math
from typing import Any, Dict, List, Optional

from . import basestonk, coingecko, market_data, solana
from .universe import fetch_tokens

NETWORK_NAME = {"base": "Base", "solana": "Solana"}

PROFILES = {
    "conservative": {"momentum": 0.2, "quality": 0.4, "low_vol": 0.4},
    "balanced": {"momentum": 0.4, "quality": 0.4, "low_vol": 0.2},
    "aggressive": {"momentum": 0.6, "quality": 0.3, "low_vol": 0.1},
}
MIN_DAYS = 120


def _z(vals: Dict[str, Optional[float]]) -> Dict[str, float]:
    xs = [v for v in vals.values() if v is not None]
    if len(xs) < 2:
        return {k: 0.0 for k in vals}
    m = sum(xs) / len(xs)
    sd = (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5 or 1.0
    return {k: max(-3.0, min(3.0, (v - m) / sd)) if v is not None else 0.0 for k, v in vals.items()}


def forensic_flags(s: Dict[str, Any]) -> List[Dict[str, str]]:
    flags = []
    if s.get("drawdown_from_high") is not None and s["drawdown_from_high"] <= -30:
        flags.append({"flag": "DISTRESSED", "detail": f"{s['drawdown_from_high']:.1f}% below its 1y high"})
    if s.get("vol_1y") is not None and s["vol_1y"] >= 60:
        flags.append({"flag": "HIGH VOLATILITY", "detail": f"{s['vol_1y']:.0f}% annualised volatility"})
    if s.get("ret_1m") is not None and s["ret_1m"] <= -15:
        flags.append({"flag": "FALLING KNIFE", "detail": f"{s['ret_1m']:.1f}% over the last month"})
    if s.get("max_drawdown_1y") is not None and s["max_drawdown_1y"] <= -50:
        flags.append({"flag": "DEEP DRAWDOWN", "detail": f"max 1y drawdown {s['max_drawdown_1y']:.1f}%"})
    return flags


def cap_weights(raw: Dict[str, float], sector_of: Dict[str, str], total: float, cap: float, sector_cap: float) -> Dict[str, float]:
    """Scale raw weights to `total`, then iteratively clip stock and sector caps and redistribute the excess."""
    w = {k: max(v, 1e-9) for k, v in raw.items()}
    s = sum(w.values())
    w = {k: total * v / s for k, v in w.items()}
    for _ in range(200):
        excess, free = 0.0, []
        for k, v in w.items():
            if v > cap + 1e-9:
                excess += v - cap
                w[k] = cap
        sectors: Dict[str, float] = {}
        for k, v in w.items():
            sectors[sector_of[k]] = sectors.get(sector_of[k], 0) + v
        for sec, tot in sectors.items():
            if tot > sector_cap + 1e-9:
                f = sector_cap / tot
                for k in w:
                    if sector_of[k] == sec:
                        excess += w[k] * (1 - f)
                        w[k] *= f
        if excess < 1e-7:
            break
        sectors = {}
        for k, v in w.items():
            sectors[sector_of[k]] = sectors.get(sector_of[k], 0) + v
        free = [k for k, v in w.items() if v < cap - 1e-9 and sectors[sector_of[k]] < sector_cap - 1e-9]
        if not free:
            break  # caps too tight: remainder stays uninvested (reported in validation)
        fs = sum(raw[k] for k in free)
        for k in free:
            w[k] += excess * raw[k] / fs
    return w


def build(constraints: Dict[str, Any]) -> Dict[str, Any]:
    c = constraints
    net = c.get("network") or "base"
    on_sol = net == "solana"
    where = NETWORK_NAME[net]
    tokens = solana.stocks() if on_sol else fetch_tokens()
    theme_members = set()
    from .strategy import THEMES
    for th in c.get("themes", []):
        theme_members |= set(THEMES.get(th, []))

    def prescreen(t):
        tk = t["ticker"]
        if t["total_supply"] <= 0 or t["paused_features"] or tk in c["exclude_tickers"] or t["sector"] in c["exclude_sectors"]:
            return False
        scoped = c["include_sectors"] or theme_members
        return not scoped or tk in c["include_tickers"] or tk in theme_members or t["sector"] in c["include_sectors"]

    # Only fetch price history for names that can still qualify.
    hist = market_data.histories(sorted({t["ticker"] for t in tokens if prescreen(t)}) + [market_data.BENCHMARK])
    bench = hist.get(market_data.BENCHMARK)
    if on_sol:
        onchain = {"error": None, "at": solana.issuer_tokens()["as_of"]}
        launches: Dict[str, int] = {}
        floor = solana.MIN_DEPTH_USD
        market = solana.market_for
    else:
        onchain = basestonk.markets()
        launches = basestonk.launch_counts()
        floor = basestonk.MIN_DEPTH_USD

        def market(t):
            return basestonk.market_for(t["ticker"], t["contract_address"], onchain)
    if c.get("require_base_market") and onchain["error"]:
        return {"error": f"{where} liquidity can't be checked right now (BaseStonk API unavailable). Try again, or build "
                         "without the on-chain market rule.", "constraints": c}
    max_prem = c.get("max_premium_pct") if on_sol else None

    # Solana: a pool can look deep yet be thin at the current price, so the tradable rule also asks Jupiter to fill a
    # $1,000 buy. Quotes are fetched together, only for tokens that have passed every other screen.
    fills: Dict[str, Dict[str, Any]] = {}
    if on_sol and c.get("require_base_market"):
        fills = solana.fill_checks([t for t in tokens if prescreen(t) and market(t)["has_dex_market"]])

    eligible, ineligible = [], []
    for t in tokens:
        tk = t["ticker"]
        reason = None
        if t["total_supply"] <= 0:
            reason = f"No tokens in circulation on {where} (zero supply)"
        elif t["paused_features"]:
            reason = f"Token paused on {where} ({', '.join(t['paused_features'])})"
        elif tk in c["exclude_tickers"]:
            reason = "Excluded by your instructions"
        elif t["sector"] in c["exclude_sectors"]:
            reason = f"Sector '{t['sector']}' excluded by your instructions"
        elif c["include_sectors"] and t["sector"] not in c["include_sectors"] and tk not in c["include_tickers"] \
                and tk not in theme_members:
            reason = "Outside the sectors/themes you asked for"
        elif theme_members and not c["include_sectors"] and tk not in theme_members and tk not in c["include_tickers"]:
            reason = "Outside the themes you asked for"
        h = hist.get(tk)
        st = market_data.stats(h, bench) if h else None
        if not reason and (not st or st["days"] < MIN_DAYS):
            reason = "Insufficient public price history (private/pre-IPO or newly listed)" if not st else f"Only {st['days']} days of price history"
        if not reason and c.get("max_volatility_pct") and st["vol_1y"] and st["vol_1y"] > c["max_volatility_pct"]:
            reason = f"Volatility {st['vol_1y']:.0f}% above your {c['max_volatility_pct']:.0f}% limit"
        m = market(t) if not reason else None
        if not reason and c.get("require_base_market") and not m["has_dex_market"]:
            reason = f"No DEX market on {where} (under ${floor:,.0f} of pool liquidity, per " \
                     f"{'CoinGecko on-chain data' if on_sol else 'BaseStonk'})"
        if not reason and fills and t["mint"] in fills:
            q = fills[t["mint"]]
            if not q.get("available"):
                reason = f"No Jupiter route for a ${solana.FILL_TEST_USD:,.0f} buy"
            elif q["price_impact_pct"] > solana.FILL_MAX_IMPACT_PCT:
                reason = (f"A ${solana.FILL_TEST_USD:,.0f} buy would move the price {q['price_impact_pct']:.1f}% (Jupiter): "
                          f"the pool is thinner near the price than its ${m['liquidity_usd']:,.0f} suggests")
        if not reason and max_prem is not None:
            prem = m.get("premium_pct")
            if prem is None:
                reason = "No liquid market to check its price against fair value"
            elif abs(prem) > max_prem:
                reason = f"Trades {abs(prem):.2f}% {'above' if prem > 0 else 'below'} fair value (your limit {max_prem:g}%)"
        row = {**t, "stats": st}
        (ineligible if reason else eligible).append({**row, "reason": reason} if reason else row)

    if not eligible:
        return {"error": "No eligible tokenized stocks match these constraints.", "ineligible": ineligible, "constraints": c}

    prof = PROFILES[c["risk_profile"]]
    mom = _z({e["ticker"]: (e["stats"]["ret_6m"] if e["stats"]["ret_6m"] is not None else e["stats"]["ret_3m"]) for e in eligible})
    qual = _z({e["ticker"]: e["stats"]["sharpe_like"] for e in eligible})
    lowv = _z({e["ticker"]: -(e["stats"]["vol_1y"] or 0) for e in eligible})
    for e in eligible:
        k = e["ticker"]
        e["factor_scores"] = {"momentum": round(mom[k], 2), "quality": round(qual[k], 2), "low_vol": round(lowv[k], 2)}
        e["composite"] = round(sum(prof[f] * e["factor_scores"][f] for f in prof), 3)
        e["flags"] = forensic_flags(e["stats"])

    # Fundamentals: re-rank the strongest price-factor candidates with revenue growth and net margin.
    from . import research
    pre = sorted(eligible, key=lambda e: e["composite"], reverse=True)[: max(c["holdings"] * 3, len(c["include_tickers"]))]
    funds = research.fundamentals_many([e["ticker"] for e in pre])
    g = _z({k: (v or {}).get("revenue_growth_pct") for k, v in funds.items()})
    m = _z({k: (v or {}).get("net_margin_pct") for k, v in funds.items()})
    for e in pre:
        f = funds.get(e["ticker"])
        e["fundamentals"] = f
        if f:
            e["factor_scores"]["fundamentals"] = round((g[e["ticker"]] + m[e["ticker"]]) / 2, 2)
            e["composite"] = round(e["composite"] + 0.3 * e["factor_scores"]["fundamentals"], 3)
        e["flags"] = e["flags"] + research.fundamental_flags(f)
    ranked = sorted(pre, key=lambda e: e["composite"], reverse=True) + [e for e in eligible if e not in pre]
    forced = [e for e in ranked if e["ticker"] in c["include_tickers"]]
    chosen = forced + [e for e in ranked if e not in forced][: max(0, c["holdings"] - len(forced))]
    chosen = chosen[: max(c["holdings"], len(forced))]

    if c["weighting"] == "equal":
        raw = {e["ticker"]: 1.0 for e in chosen}
    elif c["weighting"] == "score":
        raw = {e["ticker"]: math.exp(e["composite"]) for e in chosen}
    else:
        raw = {e["ticker"]: 1.0 / max(e["stats"]["vol_1y"] or 30, 5) for e in chosen}
    invest = 100 - c["cash_reserve_pct"]
    sector_of = {e["ticker"]: e["sector"] for e in chosen}
    w = cap_weights(raw, sector_of, invest, c["max_weight_pct"], c["max_sector_pct"])
    uninvested = round(invest - sum(w.values()), 4)

    holdings = []
    for e in sorted(chosen, key=lambda e: -w[e["ticker"]]):
        holdings.append({
            "ticker": e["ticker"], "symbol": e["symbol"], "name": e["name"], "sector": e["sector"],
            "contract_address": e["contract_address"], "icon_url": e["icon_url"], "multiplier": e["multiplier"],
            "weight_pct": round(w[e["ticker"]], 2), "price": e["stats"]["price"],
            "token_price": round(e["stats"]["price"] * (e["multiplier"] or 1), 4),
            "nav_price": e.get("nav_price"), "stats": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in e["stats"].items()},
            "factor_scores": e["factor_scores"], "composite": e["composite"], "flags": e["flags"],
            "fundamentals": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in (e.get("fundamentals") or {}).items() if k != "revenue_history"} or None,
            "forced": e["ticker"] in c["include_tickers"],
            "network": net,
            **({"issuer": e["issuer"], "issuer_name": e["issuer_name"], "mint": e["mint"],
                "explorer": f"https://solscan.io/token/{e['mint']}", "solana_market": market(e)} if on_sol else
               {"explorer": f"https://basescan.org/token/{e['contract_address']}",
                "basescan": f"https://basescan.org/address/{e['contract_address']}",
                "base_market": basestonk.market_for(e["ticker"], e["contract_address"], onchain, launches)}),
        })

    sectors: Dict[str, float] = {}
    for h in holdings:
        sectors[h["sector"]] = round(sectors.get(h["sector"], 0) + h["weight_pct"], 2)

    checks = [
        {"check": "Weights + cash = 100%", "pass": abs(sum(h["weight_pct"] for h in holdings) + c["cash_reserve_pct"] + max(uninvested, 0) - 100) < 0.05,
         "detail": f"{sum(h['weight_pct'] for h in holdings):.2f}% stocks + {c['cash_reserve_pct']:.1f}% cash" + (f" + {uninvested:.2f}% unallocated (caps too tight)" if uninvested > 0.01 else "")},
        {"check": f"Max {c['max_weight_pct']:.0f}% per stock", "pass": all(h["weight_pct"] <= c["max_weight_pct"] + 0.01 for h in holdings),
         "detail": f"largest {max(h['weight_pct'] for h in holdings):.2f}%"},
        {"check": f"Max {c['max_sector_pct']:.0f}% per sector", "pass": all(v <= c["max_sector_pct"] + 0.01 for v in sectors.values()),
         "detail": f"largest sector {max(sectors.values()):.2f}%"},
        {"check": "No excluded names or sectors", "pass": not any(h["ticker"] in c["exclude_tickers"] or h["sector"] in c["exclude_sectors"] for h in holdings),
         "detail": f"{len(c['exclude_tickers'])} tickers, {len(c['exclude_sectors'])} sectors excluded"},
        {"check": "Required names included", "pass": all(any(h["ticker"] == t for h in holdings) for t in c["include_tickers"] if t not in {i["ticker"] for i in ineligible}),
         "detail": ", ".join(c["include_tickers"]) or "none requested"},
        {"check": f"{c['holdings']} holdings requested", "pass": len(holdings) == c["holdings"],
         "detail": f"{len(holdings)} selected from {len(eligible)} eligible"}
        if c.get("holdings_explicit") or len(holdings) >= c["holdings"] or len(holdings) < len(eligible) else
        {"check": "Holdings", "pass": True,
         "detail": f"all {len(holdings)} eligible stocks held (no count was set; the default is {c['holdings']})"},
        {"check": f"Every holding is a live {where} token",
         "pass": all(h["contract_address"] and (not on_sol or (h["solana_market"] or {}).get("available")) for h in holdings),
         "detail": "mints from CoinGecko, each read on chain over Solana RPC" if on_sol else "contract addresses from Coinbase Tokenized Stocks API"},
    ]
    mk = "solana_market" if on_sol else "base_market"
    src = "CoinGecko on-chain data" if on_sol else "BaseStonk"
    traded = [h for h in holdings if h[mk]["has_dex_market"]]
    if c.get("require_base_market"):
        checks.append({"check": f"Every holding trades on {where}", "pass": len(traded) == len(holdings),
                       "detail": f"{len(traded)} of {len(holdings)} have a DEX pool with at least ${floor:,.0f} of liquidity ({src})"})
    else:
        checks.append({"check": f"Tradable on {where}", "pass": None, "info": True,
                       "detail": (f"{len(traded)} of {len(holdings)} have a DEX pool on {where} ({src}). The rest trade through the "
                                  "issuer or your tokenized-stock provider.") if not onchain["error"] else
                       "BaseStonk API unavailable; on-chain liquidity not checked."})
    if max_prem is not None:
        worst = max((abs(h[mk].get("premium_pct") or 0) for h in holdings), default=0)
        checks.append({"check": f"Every holding within {max_prem:g}% of fair value",
                       "pass": all(h[mk].get("premium_pct") is not None and abs(h[mk]["premium_pct"]) <= max_prem for h in holdings),
                       "detail": f"largest gap {worst:.2f}% (DEX price vs stock price x multiplier)"})
    if on_sol:
        held = [e for e in chosen if e.get("mint")]
        missing = [e for e in held if e["mint"] not in fills]
        if missing:
            fills.update(solana.fill_checks(missing))
        for h in holdings:
            q = fills.get(h["mint"]) or {}
            h["fill_test"] = {"usd": solana.FILL_TEST_USD, "available": bool(q.get("available")),
                              "price_impact_pct": q.get("price_impact_pct"), "route": q.get("route")}
        ok = [h for h in holdings if h["fill_test"]["available"] and h["fill_test"]["price_impact_pct"] <= solana.FILL_MAX_IMPACT_PCT]
        bad = [h for h in holdings if h not in ok]
        detail = (f"{len(ok)} of {len(holdings)} fill a ${solana.FILL_TEST_USD:,.0f} buy within {solana.FILL_MAX_IMPACT_PCT:g}% price "
                  f"impact (Jupiter quote)") + (": not " + ", ".join(
                      f"{h['symbol']} ({h['fill_test']['price_impact_pct']:.1f}%)" if h["fill_test"]["available"] else f"{h['symbol']} (no route)"
                      for h in bad[:4]) if bad else "")
        if c.get("require_base_market"):
            checks.append({"check": f"Every holding fills ${solana.FILL_TEST_USD:,.0f} on chain", "pass": not bad, "detail": detail})
        else:
            checks.append({"check": f"Fills ${solana.FILL_TEST_USD:,.0f} on chain", "pass": None, "info": True, "detail": detail})
        dual = [h for h in holdings if h["solana_market"].get("alternatives")]
        checks.append({"check": "Deepest token chosen for each stock", "pass": None, "info": True,
                       "detail": f"{len(dual)} of {len(holdings)} stocks also have a token from another issuer; each holding uses "
                                 "the token with the deeper DEX liquidity."})
    forced_missing = [t for t in c["include_tickers"] if t in {i["ticker"] for i in ineligible}]
    if forced_missing:
        checks.append({"check": "Requested names eligible", "pass": False,
                       "detail": "Not eligible: " + ", ".join(f"{t} ({next(i['reason'] for i in ineligible if i['ticker'] == t)})" for t in forced_missing)})

    return {
        "constraints": c,
        "holdings": holdings,
        "cash_pct": c["cash_reserve_pct"],
        "unallocated_pct": max(uninvested, 0),
        "network": net,
        "onchain_liquidity": {"network": net, "with_dex_market": len(traded), "holdings": len(holdings), "floor_usd": floor,
                              "source": coingecko.source() + " on-chain (Solana)" if on_sol else "BaseStonk API (api.basestonk.io)",
                              "as_of": onchain.get("at"), "error": onchain["error"]},
        **({} if on_sol else {"base_liquidity": {"with_dex_market": len(traded), "holdings": len(holdings),
                                                 "source": "BaseStonk API (api.basestonk.io)", "as_of": onchain.get("at"),
                                                 "error": onchain["error"]}}),
        "sector_exposure": dict(sorted(sectors.items(), key=lambda x: -x[1])),
        "validation": checks,
        "risk": portfolio_risk({h["ticker"]: h["weight_pct"] / 100 for h in holdings}, hist, bench),
        "backtest": backtest({h["ticker"]: h["weight_pct"] / 100 for h in holdings}, hist, bench, c["cash_reserve_pct"] / 100),
        "eligible_count": len(eligible),
        "universe_count": len(tokens),
        "ineligible": [{"ticker": i["ticker"], "symbol": i["symbol"], "name": i["name"], "reason": i["reason"]} for i in ineligible],
        "method": {
            "factors": "momentum = 6m return; quality = 1y return / 1y volatility; low_vol = -1y volatility, each z-scored across eligible names "
                       "and clipped to +/-3. The top 3x candidates are then re-ranked with fundamentals (z of revenue growth and net margin, weight 0.3).",
            "profile_weights": PROFILES[c["risk_profile"]],
            "weighting": c["weighting"],
            "caps": "Stock and sector caps applied by iterative water-filling; any excess that cannot be placed stays unallocated.",
            "data": ("Universe: xStocks and Ondo stock tokens on Solana (CoinGecko). Token state: each Token-2022 mint read over Solana "
                     "RPC (multiplier, pause switch, supply). Prices: 1y daily adjusted closes of the underlying equity. Token price = "
                     "underlying price x multiplier. DEX liquidity and price: CoinGecko on-chain data. Where both issuers list a stock, "
                     "the token with the deeper liquidity is held.") if on_sol else
                    ("Universe and contracts: Coinbase Tokenized Stocks API (Base). Prices: 1y daily adjusted closes of the underlying equity. "
                     "Token price = underlying price x multiplier. On-chain DEX liquidity and oracle prices: BaseStonk API."),
        },
    }


def _aligned(weights: Dict[str, float], hist: Dict[str, Any]):
    rets = {k: market_data.returns(hist[k]) for k in weights if hist.get(k)}
    if not rets:
        return [], {}
    days = sorted(set.intersection(*[set(r) for r in rets.values()]))
    return days, rets


def portfolio_risk(weights: Dict[str, float], hist: Dict[str, Any], bench) -> Dict[str, Any]:
    days, rets = _aligned(weights, hist)
    hhi = round(sum((w * 100) ** 2 for w in weights.values()))
    out = {"hhi": hhi, "effective_holdings": round(1 / sum(w * w for w in weights.values()), 1) if weights else 0,
           "top_holding_pct": round(100 * max(weights.values()), 2) if weights else 0}
    if len(days) < 30:
        return out
    port = [sum(weights[k] * rets[k][d] for k in rets) for d in days]
    m = sum(port) / len(port)
    out["volatility_pct"] = round((sum((x - m) ** 2 for x in port) / (len(port) - 1)) ** 0.5 * math.sqrt(252) * 100, 2)
    if bench:
        rb = market_data.returns(bench)
        common = [i for i, d in enumerate(days) if d in rb]
        if len(common) > 30:
            xa = [port[i] for i in common]
            xb = [rb[days[i]] for i in common]
            ma, mb = sum(xa) / len(xa), sum(xb) / len(xb)
            var = sum((y - mb) ** 2 for y in xb)
            out["beta_vs_spy"] = round(sum((x - ma) * (y - mb) for x, y in zip(xa, xb)) / var, 2) if var else None
    return out


def backtest(weights: Dict[str, float], hist: Dict[str, Any], bench, cash: float) -> Dict[str, Any]:
    days, rets = _aligned(weights, hist)
    if len(days) < 30:
        return {"available": False, "reason": "Not enough overlapping price history."}
    invested = sum(weights.values())
    v, series, peak, mdd = 1.0, [], 1.0, 0.0
    rb = market_data.returns(bench) if bench else {}
    b, bseries = 1.0, []
    for d in days:
        v *= 1 + sum(weights[k] * rets[k][d] for k in rets)  # daily rebalanced; cash earns 0
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
        b *= 1 + rb.get(d, 0.0)
        series.append({"t": d, "index": round(v * 100, 2), "spy": round(b * 100, 2)})
    step = max(1, len(series) // 120)
    return {
        "available": True, "days": len(days), "return_pct": round((v - 1) * 100, 2), "spy_return_pct": round((b - 1) * 100, 2),
        "max_drawdown_pct": round(mdd * 100, 2), "series": series[::step] + ([series[-1]] if series[-1] not in series[::step] else []),
        "caveat": "In-sample illustration: constant weights rebalanced daily over the same year used to select the stocks "
                  "(look-ahead and survivorship bias). Not a forecast or investment advice.",
    }
