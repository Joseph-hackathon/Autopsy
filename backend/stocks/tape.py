"""
The on-chain stock market at a glance: where tokenized stocks actually trade, how far their prices sit from fair value,
and what the issuers can do to the tokens. Every insight is computed from the rows it cites; nothing is estimated.

Fair value = the underlying stock's latest price (last close when US markets are shut) x the token's multiplier.
Premium = DEX price / fair value - 1, reported only where the pool is deep enough for its price to be a real mark.
"""
import statistics
import time
from typing import Any, Dict, List, Optional

from . import basestonk, coingecko, market_data, solana
from .universe import fetch_tokens

# A premium is headline-worthy only on pools this deep; shallower ones are listed but not ranked.
HEADLINE_DEPTH_USD = 50_000.0


def _usd(v: Optional[float]) -> str:
    if v is None:
        return "-"
    for div, unit in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if abs(v) >= div:
            return f"${v / div:.2f}{unit}" if unit != "k" else f"${v / div:.0f}k"
    return f"${v:,.0f}"


def _pct(v: float, digits: int = 2) -> str:
    return f"{abs(v):.{digits}f}%"


def _row(r: Dict[str, Any]) -> Dict[str, Any]:
    keep = ("symbol", "ticker", "name", "issuer", "issuer_name", "mint", "icon_url", "sector", "liquidity_usd",
            "volume_24h_usd", "dex_price_usd", "fair_value_usd", "underlying_price", "premium_pct", "multiplier",
            "depth", "has_dex_market", "paused", "explorer")
    out = {k: r.get(k) for k in keep}
    s = r.get("state") or {}
    out["pending_multiplier"] = s.get("pending_multiplier")
    out["permanent_delegate"] = s.get("permanent_delegate")
    out["pausable"] = s.get("pausable")
    out["turnover"] = round(r["volume_24h_usd"] / r["liquidity_usd"], 2) if r.get("liquidity_usd") else None
    return out


def insights(rows: List[Dict[str, Any]], network: str, us_open: bool, issuers: Dict[str, Dict[str, Any]],
             floor: float) -> List[Dict[str, Any]]:
    net = "Solana" if network == "solana" else "Base"
    out: List[Dict[str, Any]] = []
    live = sorted([r for r in rows if r["has_dex_market"]], key=lambda r: -r["liquidity_usd"])
    total = sum(r["liquidity_usd"] for r in rows) or 0.0
    if not live:
        return [{"id": "empty", "title": f"No stock token on {net} has a DEX pool deeper than {_usd(floor)} right now.",
                 "body": "On-chain liquidity is too thin to price these tokens from DEX trades.", "tickers": []}]

    top = live[0]
    out.append({"id": "deepest", "tone": "lead",
                "title": f"{top['symbol']} is the deepest stock token on {net}.",
                "body": f"{_usd(top['liquidity_usd'])} of DEX liquidity and {_usd(top['volume_24h_usd'])} traded in the last 24 hours"
                        + (f", {top['turnover']:.2f}x its pool." if top.get("turnover") else "."),
                "tickers": [top["symbol"]]})

    if len(live) >= 5 and total:
        five = live[:5]
        share = 100 * sum(r["liquidity_usd"] for r in five) / total
        out.append({"id": "concentration",
                    "title": f"Five tokens hold {share:.0f}% of all on-chain stock liquidity on {net}.",
                    "body": f"{', '.join(r['symbol'] for r in five)} hold {_usd(sum(r['liquidity_usd'] for r in five))} of {_usd(total)}. "
                            f"Only {len(live)} of {len(rows)} stock tokens have a pool deeper than {_usd(floor)}.",
                    "tickers": [r["symbol"] for r in five]})

    if len(issuers) > 1 and total:
        lead = max(issuers.values(), key=lambda i: i["liquidity_usd"])
        other = [i for i in issuers.values() if i is not lead]
        o = other[0]
        share = 100 * lead["liquidity_usd"] / total
        share_txt = f"{share:.1f}" if share >= 99.5 else f"{share:.0f}"
        out.append({"id": "issuers",
                    "title": f"{lead['name']} holds {share_txt}% of the liquidity with {lead['tokens']} tokens; "
                             f"{o['name']} lists {o['tokens']}.",
                    "body": f"{o['name']}: {o['with_market']} of {o['tokens']} tokens {'has' if o['with_market'] == 1 else 'have'} a real "
                            f"pool ({_usd(o['liquidity_usd'])} in all). "
                            f"{lead['name']}: {lead['with_market']} of {lead['tokens']} ({_usd(lead['liquidity_usd'])}). "
                            "Listing a token is not the same as giving it a market.",
                    "tickers": []})

    priced = [r for r in live if r["premium_pct"] is not None and r["liquidity_usd"] >= HEADLINE_DEPTH_USD]
    if priced:
        med = statistics.median(abs(r["premium_pct"]) for r in priced)
        hi = max(priced, key=lambda r: r["premium_pct"])
        lo = min(priced, key=lambda r: r["premium_pct"])
        if us_open:
            title = f"Median gap to fair value: {_pct(med)} across {len(priced)} liquid tokens."
            body = "US markets are open, so fair value uses the live stock price."
        else:
            title = f"US markets are closed. On-chain prices sit a median {_pct(med)} from the last close."
            body = ("Stock tokens trade around the clock; the stocks don't. Gaps that open while the market is shut "
                    "show where on-chain traders expect the next open.")
        out.append({"id": "drift", "title": title, "body": body + f" Measured on {len(priced)} tokens with pools above "
                    f"{_usd(HEADLINE_DEPTH_USD)}.", "tickers": []})
        for r, word in ((hi, "above"), (lo, "below")):
            if (word == "above" and r["premium_pct"] > 0) or (word == "below" and r["premium_pct"] < 0):
                out.append({"id": f"premium-{word}", "tone": "up" if word == "above" else "down",
                            "title": f"{r['symbol']} trades {_pct(r['premium_pct'])} {word} fair value.",
                            "body": f"DEX price ${r['dex_price_usd']:,.2f} vs {r['ticker']} ${r['underlying_price']:,.2f} x "
                                    f"{r['multiplier']:.4f} multiplier = ${r['fair_value_usd']:,.2f}. Pool depth {_usd(r['liquidity_usd'])}.",
                            "tickers": [r["symbol"]]})

    # a sector moving away from the rest: on-chain traders pricing news the stock market hasn't opened for yet
    if len(priced) >= 6:
        overall = statistics.median(r["premium_pct"] for r in priced)
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for r in priced:
            groups.setdefault(r.get("sector") or "Other", []).append(r)
        lead = max(((sec, v) for sec, v in groups.items() if len(v) >= 2),
                   key=lambda sv: abs(statistics.median(r["premium_pct"] for r in sv[1])), default=None)
        if lead:
            sec, v = lead
            med = statistics.median(r["premium_pct"] for r in v)
            if abs(med) >= 1.0 and abs(med) >= 2 * abs(overall):
                v = sorted(v, key=lambda r: -abs(r["premium_pct"]))
                out.append({"id": "sector", "tone": "up" if med > 0 else "down",
                            "title": f"{sec} tokens are {'running ahead of' if med > 0 else 'lagging'} their stocks: median "
                                     f"{'+' if med > 0 else '-'}{_pct(med)}.",
                            "body": ", ".join(f"{r['symbol']} {r['premium_pct']:+.2f}%" for r in v[:4])
                                    + f", against {overall:+.2f}% for all {len(priced)} liquid tokens."
                                    + ("" if us_open else " The stocks reopen at the next US session; the gap shows the move "
                                                          "on-chain traders expect."),
                            "tickers": [r["symbol"] for r in v[:4]]})

    # the same stock from two issuers
    by: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by.setdefault(r["ticker"], []).append(r)
    both = {k: v for k, v in by.items() if len({x["issuer"] for x in v}) > 1}
    contested = sorted(((k, sorted(v, key=lambda x: -x["liquidity_usd"])) for k, v in both.items()),
                       key=lambda kv: -kv[1][0]["liquidity_usd"])
    if contested:
        k, v = contested[0]
        a, b = v[0], v[1]
        ratio = (a["liquidity_usd"] / b["liquidity_usd"]) if b["liquidity_usd"] else None
        out.append({"id": "same-stock",
                    "title": f"{len(both)} stocks have tokens from both issuers. Depth decides which one to hold.",
                    "body": f"{k}: {a['symbol']} has {_usd(a['liquidity_usd'])} of liquidity, {b['symbol']} {_usd(b['liquidity_usd'])}"
                            + (f" ({ratio:,.0f}x deeper)." if ratio and ratio >= 2 else ".")
                            + " Autopsy's Solana index picks the deeper token for every stock.",
                    "tickers": [a["symbol"], b["symbol"]]})

    states = [r for r in rows if r.get("state")]
    if states:
        pausable = sum(1 for r in states if r["state"].get("pausable"))
        delegate = sum(1 for r in states if r["state"].get("permanent_delegate"))
        pending = sorted([r for r in states if r["state"].get("pending_multiplier")],
                         key=lambda r: r["state"]["pending_multiplier"]["effective_at"])
        body = (f"{pausable} of {len(states)} mints have a pause switch and {delegate} have a permanent delegate, an address that can "
                "move or burn tokens in any wallet. That is how issuers enforce compliance; it also means the token is a claim "
                "on the issuer, not a share.")
        if pending:
            nxt = pending[0]["state"]["pending_multiplier"]
            body += (f" {len(pending)} mints already have a multiplier change scheduled on chain (next: {pending[0]['symbol']} to "
                     f"{nxt['multiplier']:.4f} on {nxt['effective_at'][:10]}).")
        out.append({"id": "controls", "title": f"Every {net} stock token here can be frozen by its issuer." if pausable == len(states)
                    else f"{pausable} of {len(states)} stock tokens can be frozen by their issuer.",
                    "body": body, "tickers": [p["symbol"] for p in pending[:3]]})
    return out


def _issuers(rows: List[Dict[str, Any]], names: Dict[str, str]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    total = sum(r["liquidity_usd"] for r in rows) or 1.0
    for r in rows:
        i = out.setdefault(r["issuer"], {"key": r["issuer"], "name": names.get(r["issuer"], r["issuer"]), "tokens": 0,
                                          "with_market": 0, "liquidity_usd": 0.0, "volume_24h_usd": 0.0})
        i["tokens"] += 1
        i["with_market"] += 1 if r["has_dex_market"] else 0
        i["liquidity_usd"] += r["liquidity_usd"]
        i["volume_24h_usd"] += r["volume_24h_usd"]
    for i in out.values():
        i["share_pct"] = round(100 * i["liquidity_usd"] / total, 2)
        i["liquidity_usd"] = round(i["liquidity_usd"], 2)
        i["volume_24h_usd"] = round(i["volume_24h_usd"], 2)
    return out


def _summary(rows, issuers, network, us_open, ins, sources, as_of, floor, coverage=None, errors=None) -> Dict[str, Any]:
    live = [r for r in rows if r["has_dex_market"]]
    priced = [r for r in live if r["premium_pct"] is not None and r["liquidity_usd"] >= HEADLINE_DEPTH_USD]
    return {
        "network": network, "as_of": as_of, "us_market_open": us_open,
        "totals": {"tokens": len(rows), "stocks": len({r["ticker"] for r in rows}), "with_market": len(live),
                   "liquidity_usd": round(sum(r["liquidity_usd"] for r in rows), 2),
                   "volume_24h_usd": round(sum(r["volume_24h_usd"] for r in rows), 2),
                   "median_abs_premium_pct": round(statistics.median(abs(r["premium_pct"]) for r in priced), 3) if priced else None,
                   "priced": len(priced)},
        "issuers": list(issuers.values()), "insights": ins,
        "rows": sorted((_row(r) for r in rows), key=lambda r: -(r["liquidity_usd"] or 0)),
        "method": {"fair_value": "Underlying stock price (live while US markets are open, else the last close) x the token's multiplier.",
                   "premium": f"DEX price / fair value - 1, shown for tokens with at least {_usd(floor)} of pool "
                              f"liquidity; headline figures use pools above {_usd(HEADLINE_DEPTH_USD)}.",
                   "sources": sources},
        "coverage": coverage, "errors": errors or [],
    }


_cache: Dict[str, Any] = {}


def solana_market() -> Dict[str, Any]:
    hit = _cache.get("solana")
    if hit and time.time() - hit[0] < 180:
        return hit[1]
    d = solana.issuer_tokens()
    rows = [{**r, "explorer": r["solscan"]} for r in d["tokens"]]
    us_open = market_data.us_market_open()
    iss = _issuers(rows, {k: v["name"] for k, v in solana.ISSUERS.items()})
    out = _summary(rows, iss, "solana", us_open, insights(rows, "solana", us_open, iss, solana.MIN_DEPTH_USD),
                   [f"Tokens, mints and on-chain DEX liquidity, price and volume: {coingecko.source()}",
                    "Multiplier, pause switch, permanent delegate and supply: read from each Token-2022 mint over Solana RPC",
                    "Stock prices: Yahoo Finance"], d["as_of"], solana.MIN_DEPTH_USD, d.get("coverage"), d.get("errors"))
    _cache["solana"] = (time.time(), out)
    return out


def base_market() -> Dict[str, Any]:
    """The same view for Coinbase's stock tokens on Base: the tokens with a DEX pool (per BaseStonk), priced from
    CoinGecko on-chain data, against the stock price x multiplier."""
    hit = _cache.get("base")
    if hit and time.time() - hit[0] < 120:
        return hit[1]
    tokens = [t for t in fetch_tokens() if t["total_supply"] > 0]
    snap = basestonk.markets()
    pooled = [t for t in tokens if (snap["markets"].get(str(t["contract_address"]).lower()) or {}).get("liquidity_usd")]
    pooled.sort(key=lambda t: -snap["markets"][t["contract_address"].lower()]["liquidity_usd"])
    chain = coingecko.onchain_tokens("base", [t["contract_address"] for t in pooled])
    quotes = market_data.quotes([t["ticker"] for t in tokens])
    rows = []
    for t in tokens:
        bs = snap["markets"].get(str(t["contract_address"]).lower()) or {}
        m = chain.get(str(t["contract_address"]).lower()) or {}
        q = quotes.get(t["ticker"]) or {}
        liq = bs.get("liquidity_usd") or m.get("liquidity_usd") or 0.0
        depth = basestonk._depth(liq, bs.get("state")) if bs else "none"
        fair = q["price"] * (t["multiplier"] or 1) if q.get("price") else None
        dex = m.get("price_usd")
        rows.append({**t, "issuer": "coinbase", "issuer_name": "Coinbase", "mint": t["contract_address"],
                     "liquidity_usd": round(liq, 2), "volume_24h_usd": round(m.get("volume_24h_usd") or 0.0, 2),
                     "dex_price_usd": dex, "fair_value_usd": round(fair, 4) if fair else None, "underlying_price": q.get("price"),
                     "premium_pct": round((dex / fair - 1) * 100, 3) if dex and fair and depth != "none" else None,
                     "depth": depth, "has_dex_market": depth != "none", "paused": bool(t["paused_features"]),
                     "state": None, "explorer": f"https://basescan.org/token/{t['contract_address']}"})
    us_open = market_data.us_market_open()
    iss = _issuers(rows, {"coinbase": "Coinbase"})
    out = _summary(rows, iss, "base", us_open, insights(rows, "base", us_open, iss, basestonk.MIN_DEPTH_USD),
                   ["Tokens and multipliers: Coinbase Tokenized Stocks API", "Pool liquidity: BaseStonk API",
                    f"DEX price and 24h volume: {coingecko.source()} (on-chain, Base)", "Stock prices: Yahoo Finance"],
                   snap.get("at") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), basestonk.MIN_DEPTH_USD,
                   {"active_tokens": len(pooled), "with_onchain_data": len(chain), "source": coingecko.source(),
                    "complete": len(chain) >= len(pooled) or (coingecko.keyed() and len(chain) > 0)},
                   [snap["error"]] if snap.get("error") else [])
    _cache["base"] = (time.time(), out)
    return out
