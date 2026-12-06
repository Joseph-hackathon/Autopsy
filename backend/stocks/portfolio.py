"""
Portfolio tracking and rebalancing against a target index.

Holdings come either from a Base wallet (balanceOf on every tokenized-stock
contract via one JSON-RPC batch, read-only) or from manual entry. The output
is a rebalancing PLAN for the user to review and execute themselves; Autopsy
never moves funds.
"""
import os
import re
from typing import Any, Dict, List, Optional

import requests

from . import basestonk, market_data
from .index_builder import forensic_flags, portfolio_risk
from .universe import fetch_tokens

RPCS = [u for u in [os.getenv("BASE_RPC_URL"), "https://base-rpc.publicnode.com", "https://mainnet.base.org", "https://base.drpc.org"] if u]
ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
MIN_TRADE_USD = 10.0


def wallet_balances(address: str) -> Dict[str, Any]:
    if not ADDR_RE.match(address or ""):
        raise ValueError("Not a valid 0x address.")
    tokens = [t for t in fetch_tokens() if t["contract_address"] and t["total_supply"] > 0]
    data = "0x70a08231" + address[2:].lower().rjust(64, "0")
    batch = [{"jsonrpc": "2.0", "id": i, "method": "eth_call", "params": [{"to": t["contract_address"], "data": data}, "latest"]}
             for i, t in enumerate(tokens)]
    out: Dict[str, float] = {}
    errors = 0
    used = None
    for start in range(0, len(batch), 40):
        chunk, resp = batch[start:start + 40], None
        for rpc in RPCS:
            try:
                r = requests.post(rpc, json=chunk, timeout=15)
                if r.status_code == 200 and isinstance(r.json(), list):
                    resp, used = r.json(), rpc
                    break
            except Exception:
                continue
        if resp is None:
            raise RuntimeError("All Base RPC endpoints failed or rate-limited")
        for item in resp:
            t = tokens[item["id"]]
            if "result" not in item:
                errors += 1
                continue
            raw = int(item["result"], 16) if item["result"] not in ("0x", None) else 0
            if raw:
                out[t["ticker"]] = raw / (10 ** (t["decimals"] or 18))
    return {"address": address, "balances": out, "tokens_checked": len(tokens), "rpc_errors": errors,
            "rpc": used, "network": "Base mainnet (8453)"}


def analyze(holdings_units: Dict[str, float], target: Optional[Dict[str, Any]] = None,
            cash_usd: float = 0.0, drift_threshold_pct: float = 5.0) -> Dict[str, Any]:
    tokens = {t["ticker"]: t for t in fetch_tokens()}
    tickers = [k for k in holdings_units if k in tokens]
    unknown = [k for k in holdings_units if k not in tokens]
    target_w = {h["ticker"]: h["weight_pct"] for h in (target or {}).get("holdings", [])}
    hist = market_data.histories(sorted(set(tickers) | set(target_w)) + [market_data.BENCHMARK])
    bench = hist.get(market_data.BENCHMARK)

    rows, total = [], cash_usd
    for k in tickers:
        t = tokens[k]
        h = hist.get(k)
        under_px = h["price"] if h else None
        token_px = (under_px * (t["multiplier"] or 1)) if under_px else t.get("nav_price")
        src = "underlying close x multiplier" if under_px else ("Chainlink NAV (Coinbase API)" if t.get("nav_price") else None)
        value = holdings_units[k] * token_px if token_px else None
        st = market_data.stats(h, bench) if h else None
        rows.append({"ticker": k, "symbol": t["symbol"], "name": t["name"], "sector": t["sector"], "units": holdings_units[k],
                     "token_price": round(token_px, 4) if token_px else None, "price_source": src,
                     "value_usd": round(value, 2) if value is not None else None,
                     "flags": forensic_flags(st) if st else [], "contract_address": t["contract_address"]})
        total += value or 0

    for r in rows:
        r["weight_pct"] = round(100 * (r["value_usd"] or 0) / total, 2) if total else 0
    sectors: Dict[str, float] = {}
    for r in rows:
        sectors[r["sector"]] = round(sectors.get(r["sector"], 0) + r["weight_pct"], 2)

    plan, drift = [], None
    if target_w and total > 0:
        cur = {r["ticker"]: r for r in rows}
        drift = 0.0
        for k in sorted(set(cur) | set(target_w)):
            cw = cur[k]["weight_pct"] if k in cur else 0.0
            tw = target_w.get(k, 0.0)
            drift += abs(cw - tw)
            px = (cur[k]["token_price"] if k in cur else None)
            if px is None and k in tokens:
                h = hist.get(k)
                px = (h["price"] * (tokens[k]["multiplier"] or 1)) if h else tokens[k].get("nav_price")
            delta_usd = (tw - cw) / 100 * total
            if abs(cw - tw) >= drift_threshold_pct or (tw == 0 and cw > 0) or (cw == 0 and tw > 0):
                if abs(delta_usd) >= MIN_TRADE_USD and px:
                    plan.append({"ticker": k, "action": "BUY" if delta_usd > 0 else "SELL", "current_pct": cw, "target_pct": tw,
                                 "usd": round(abs(delta_usd), 2), "units": round(abs(delta_usd) / px, 6),
                                 "reason": "not in target index" if tw == 0 else "missing from portfolio" if cw == 0 else f"drift {cw - tw:+.1f} pts"})
        drift = round(drift / 2, 2)  # one-way turnover needed

    # Where each trade can be filled on chain: BaseStonk's pool liquidity, and whether Bankr trades the token on Base.
    onchain = basestonk.markets() if plan else {"markets": {}, "error": None}
    for p in plan:
        m = basestonk.market_for(p["ticker"], (tokens.get(p["ticker"]) or {}).get("contract_address"), onchain)
        p["base_market"] = m
        p["pool_share_pct"] = round(100 * p["usd"] / m["liquidity_usd"], 2) if m["has_dex_market"] and m["liquidity_usd"] else None
        p["bankr_prompt"] = basestonk.bankr_prompt(p["action"], p["ticker"], p["usd"]) if m["bankr"] else None

    tgt_cash = (target or {}).get("cash_pct")
    cur_cash = round(100 * cash_usd / total, 2) if total else 0
    weights = {r["ticker"]: r["weight_pct"] / 100 for r in rows if r["weight_pct"]}
    return {
        "total_value_usd": round(total, 2), "cash_usd": cash_usd, "cash_pct": cur_cash, "target_cash_pct": tgt_cash,
        "positions": sorted(rows, key=lambda r: -(r["value_usd"] or 0)), "unknown_tickers": unknown,
        "sector_exposure": dict(sorted(sectors.items(), key=lambda x: -x[1])),
        "risk": portfolio_risk(weights, hist, bench) if weights else {},
        "drift_pct": drift, "rebalance_needed": bool(plan), "drift_threshold_pct": drift_threshold_pct,
        "rebalance_plan": sorted(plan, key=lambda p: (p["action"] != "SELL", -p["usd"])),
        "execution": {
            "liquidity_source": "BaseStonk API (api.basestonk.io)",
            "liquidity_error": onchain["error"] if plan else None,
            "bankr": "Bankr trades these Base stock tokens from your own Bankr wallet. Stock trading on Bankr needs location "
                     "verification and is not available in the US or the UK.",
        },
        "disclaimer": "Rebalancing plan only. Autopsy does not execute trades or custody funds. Coinbase tokenized stocks are "
                      "available only to eligible persons outside the US. Not investment advice.",
    }
