"""
Tokenized stocks on Solana: xStocks (Backed Finance) and Ondo Global Markets.

  Universe     CoinGecko categories (xstocks-ecosystem, ondo-tokenized-assets) and each coin's Solana mint address.
  Market       CoinGecko on-chain data per mint: DEX liquidity, 24h volume and the pool-weighted price.
  Token state  Read straight from each Token-2022 mint over Solana RPC: the scaled-UI-amount multiplier (dividends
               paid in tokens), any multiplier change already scheduled, the pause switch and the permanent delegate.
  Fair value   The underlying stock's price x the mint's multiplier. Premium = DEX price / fair value - 1.
  Execution    Jupiter quotes give the real price impact of a trade; the user signs any trade in their own wallet.

Read-only throughout: nothing here signs, holds keys or moves funds.
"""
import json
import os
import re
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from . import coingecko, market_data
from .universe import SECTOR_OF
from .redact import clean

ISSUERS = {
    "xstocks": {"name": "xStocks", "by": "Backed Finance", "category": "xstocks-ecosystem", "suffix": "x",
                "site": "https://xstocks.fi"},
    "ondo": {"name": "Ondo", "by": "Ondo Global Markets", "category": "ondo-tokenized-assets", "suffix": "on",
             "site": "https://ondo.finance/global-markets"},
}
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
RPCS = [u for u in [os.getenv("SOLANA_RPC_URL"), "https://api.mainnet-beta.solana.com"] if u]
ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

# Below this much pool liquidity a token has no real on-chain market: its DEX price is not a reliable mark,
# and a $1,000 order would take a tenth of the pool.
MIN_DEPTH_USD = 10_000.0
DEEP_USD = 250_000.0

SECTORS_FILE = Path(__file__).with_name("solana_sectors.json")
# The token list as CoinGecko returned it when last saved: used only for an issuer whose live list can't be fetched
# (rate limits), so the universe stays complete. Prices, liquidity and token state are always live.
SAVED_FILE = Path(__file__).with_name("solana_universe.json")
_cache: Dict[str, Any] = {}


# ---------- Solana RPC ----------

def _rpc(method: str, params: list) -> Any:
    last = None
    for url in RPCS:
        for attempt in range(3):
            try:
                r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=20)
                body = r.json()
                if r.status_code == 429 or (body.get("error") or {}).get("code") == 429:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                if "error" in body:
                    last = RuntimeError(body["error"].get("message", "RPC error"))
                    break
                return body["result"]
            except Exception as e:  # network error: try again, then the next endpoint
                last = e
                time.sleep(0.5)
    raise RuntimeError(f"Solana RPC unavailable: {clean(last)}")


def _ext(extensions: list, name: str) -> Dict[str, Any]:
    return next(((e.get("state") or {}) for e in extensions or [] if e.get("extension") == name), {})


def mint_state(mints: List[str]) -> Dict[str, Dict[str, Any]]:
    """Token-2022 state for each mint, read on chain (100 accounts per request)."""
    now = time.time()
    out: Dict[str, Dict[str, Any]] = {}

    def one(chunk: List[str]):
        return chunk, (_rpc("getMultipleAccounts", [chunk, {"encoding": "jsonParsed"}]) or {}).get("value") or []

    chunks = [mints[i:i + 100] for i in range(0, len(mints), 100)]
    with ThreadPoolExecutor(max_workers=3) as ex:
        for chunk, values in ex.map(one, chunks):
            for mint, acc in zip(chunk, values):
                if not acc:
                    continue
                info = ((acc.get("data") or {}).get("parsed") or {}).get("info") or {}
                exts = info.get("extensions") or []
                scaled = _ext(exts, "scaledUiAmountConfig")
                cur = float(scaled.get("multiplier") or 1)
                new = float(scaled.get("newMultiplier") or cur)
                at = int(scaled.get("newMultiplierEffectiveTimestamp") or 0)
                effective = new if at and at <= now else cur
                dec = int(info.get("decimals") or 0)
                out[mint] = {
                    "token_program": "Token-2022" if acc.get("owner") == TOKEN_2022 else "SPL Token",
                    "decimals": dec,
                    "supply": int(info.get("supply") or 0) / (10 ** dec),
                    "multiplier": effective,
                    "pending_multiplier": {"multiplier": new, "effective_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))}
                    if at > now and abs(new - effective) > 1e-12 else None,
                    "paused": bool(_ext(exts, "pausableConfig").get("paused")),
                    "pausable": bool(_ext(exts, "pausableConfig")),
                    "permanent_delegate": bool(_ext(exts, "permanentDelegate").get("delegate")),
                    "freeze_authority": bool(info.get("freezeAuthority")),
                    "mint_authority": bool(info.get("mintAuthority")),
                }
    return out


# ---------- universe ----------

def _sector_map() -> Dict[str, str]:
    if "sectors" not in _cache:
        try:
            _cache["sectors"] = json.loads(SECTORS_FILE.read_text())
        except Exception:
            _cache["sectors"] = {}
    return _cache["sectors"]


def sector_of(tickers: List[str]) -> Dict[str, str]:
    """Base's sector map first, then the saved Solana classification, then a live lookup for new listings."""
    saved = _sector_map()
    out = {t: SECTOR_OF.get(t) or saved.get(t) for t in tickers}
    missing = [t for t, s in out.items() if not s]
    if missing:
        for t, p in market_data.profiles(missing).items():
            out[t] = (p or {}).get("group") or "Other"
            saved[t] = out[t]
    return out


def _ticker(symbol: str, suffix: str) -> str:
    base = symbol[: -len(suffix)] if symbol.lower().endswith(suffix) else symbol
    return base.upper()


def _clean_name(name: str) -> str:
    return re.sub(r"\s*(?:xStocks?|\(Ondo Tokenized\)|Ondo Tokenized( Stock)?)\s*$", "", name or "").strip() or name


def _depth(liq: Optional[float]) -> str:
    if not liq or liq < MIN_DEPTH_USD:
        return "none"
    return "deep" if liq >= DEEP_USD else "thin"


def issuer_tokens(force: bool = False) -> Dict[str, Any]:
    """Every xStocks and Ondo stock token on Solana with its market, fair value and on-chain state (cached 3 minutes)."""
    hit = _cache.get("tokens")
    if hit and not force and time.time() - hit["fetched"] < 300:
        return hit
    try:
        return _load_tokens()
    except Exception:
        if hit:  # a failed refresh serves the last good snapshot rather than nothing
            return hit
        raise


def _saved() -> Dict[str, Any]:
    if "saved" not in _cache:
        try:
            _cache["saved"] = json.loads(SAVED_FILE.read_text())
        except Exception:
            _cache["saved"] = {"tokens": []}
    return _cache["saved"]


def _load_tokens() -> Dict[str, Any]:
    errors: List[str] = []
    rows: List[Dict[str, Any]] = []
    seen = set()
    list_source = {}
    try:
        plats = coingecko.platforms()
    except Exception:
        plats = None
    for key, iss in ISSUERS.items():
        coins = None
        if plats is not None:
            try:
                coins = coingecko.category_coins(iss["category"])
            except Exception:
                coins = None
        if coins is None:  # live list unavailable: the saved CoinGecko list for this issuer
            saved = [r for r in _saved()["tokens"] if r["issuer"] == key]
            list_source[key] = f"saved {_saved().get('saved_at', '')}".strip()
            for r in saved:
                if r["mint"] not in seen:
                    seen.add(r["mint"])
                    rows.append({**r, "issuer_name": iss["name"], "cg_price_usd": None})
            continue
        list_source[key] = "live"
        for c in coins:
            mint = (plats.get(c["id"]) or {}).get("solana")
            if not mint or mint in seen:
                continue
            seen.add(mint)
            tk = _ticker(c.get("symbol") or "", iss["suffix"])
            rows.append({
                "symbol": tk + iss["suffix"], "ticker": tk, "name": _clean_name(c.get("name") or tk),
                "issuer": key, "issuer_name": iss["name"], "mint": mint, "coingecko_id": c["id"],
                "icon_url": c.get("image"), "cg_price_usd": c.get("current_price"),
                "cg_market_cap_usd": c.get("market_cap"), "cg_volume_24h_usd": c.get("total_volume"),
            })
    if not rows:
        raise RuntimeError("No Solana tokenized stocks found")

    # On-chain market for every token CoinGecko sees trading; the rest have no market to read.
    # Most important first (xStocks, then by CoinGecko volume), in case the on-chain API can only answer some batches.
    active = [r["mint"] for r in sorted(rows, key=lambda r: (r["issuer"] != "xstocks", -(r["cg_volume_24h_usd"] or 0)))
              if (r["cg_volume_24h_usd"] or 0) > 0]
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_chain = ex.submit(coingecko.onchain_tokens, "solana", active)
        f_state = ex.submit(mint_state, [r["mint"] for r in rows])
        f_quotes = ex.submit(market_data.quotes, sorted({r["ticker"] for r in rows}))
        chain: Dict[str, Any] = {}
        state: Dict[str, Any] = {}
        try:
            chain = f_chain.result()
        except Exception as e:
            errors.append(f"CoinGecko on-chain data unavailable: {clean(e, 80)}")
        try:
            state = f_state.result()
        except Exception as e:
            errors.append(clean(e))
        quotes = f_quotes.result()
    sectors = sector_of(sorted({r["ticker"] for r in rows}))

    for r in rows:
        m = chain.get(r["mint"].lower()) or {}
        s = state.get(r["mint"]) or {}
        q = quotes.get(r["ticker"]) or {}
        mult = s.get("multiplier") or 1.0
        liq = m.get("liquidity_usd") or 0.0
        dex = m.get("price_usd")
        fair = q["price"] * mult if q.get("price") else None
        depth = _depth(liq)
        r.update({
            "sector": sectors.get(r["ticker"]) or "Other",
            "liquidity_usd": round(liq, 2), "volume_24h_usd": round(m.get("volume_24h_usd") or 0.0, 2),
            "dex_price_usd": dex, "depth": depth, "has_dex_market": depth != "none",
            "underlying_price": q.get("price"), "multiplier": mult,
            "fair_value_usd": round(fair, 4) if fair else None,
            # a premium means something only where the pool is deep enough to be a real mark
            "premium_pct": round((dex / fair - 1) * 100, 3) if dex and fair and depth != "none" else None,
            "state": s or None, "decimals": s.get("decimals"), "supply": s.get("supply"),
            "paused": bool(s.get("paused")),
            "solscan": f"https://solscan.io/token/{r['mint']}",
        })
    out = {"tokens": rows, "errors": errors, "fetched": time.time(),
           "as_of": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "coverage": {"active_tokens": len(active), "with_onchain_data": len(chain), "source": coingecko.source(),
                        "complete": len(chain) >= len(active) or (coingecko.keyed() and len(chain) > 0), "token_lists": list_source}}
    _cache["tokens"] = out
    return out


def _market(r: Dict[str, Any]) -> Dict[str, Any]:
    return {k: r.get(k) for k in ("symbol", "issuer", "issuer_name", "mint", "liquidity_usd", "volume_24h_usd", "dex_price_usd",
                                   "fair_value_usd", "premium_pct", "depth", "has_dex_market", "multiplier", "paused", "solscan")}


def stocks(force: bool = False) -> List[Dict[str, Any]]:
    """One row per underlying stock, in the same shape as the Base universe. When a stock has tokens from both
    issuers, the one with the deepest DEX liquidity is the one to hold; the others are listed as alternatives."""
    data = issuer_tokens(force)
    by: Dict[str, List[Dict[str, Any]]] = {}
    for r in data["tokens"]:
        by.setdefault(r["ticker"], []).append(r)
    out = []
    for tk, toks in by.items():
        toks = sorted(toks, key=lambda r: (-(r["liquidity_usd"] or 0), -(r["cg_market_cap_usd"] or 0)))
        p = toks[0]
        s = p.get("state") or {}
        out.append({
            "symbol": p["symbol"], "ticker": tk, "name": p["name"], "contract_address": p["mint"], "mint": p["mint"],
            "decimals": p.get("decimals"), "icon_url": p.get("icon_url"), "isin": None,
            "total_supply": p.get("supply") or 0.0, "multiplier": p.get("multiplier") or 1.0,
            "paused_features": ["transfers paused"] if p.get("paused") else [], "nav_price": None,
            "first_mint_date": None, "sector": p["sector"], "private": p.get("underlying_price") is None,
            "issuer": p["issuer"], "issuer_name": p["issuer_name"], "coingecko_id": p["coingecko_id"],
            "solana_market": {**_market(p), "source": "CoinGecko on-chain + Solana RPC", "available": True,
                              "controls": {k: s.get(k) for k in ("pausable", "permanent_delegate", "freeze_authority",
                                                                  "mint_authority", "token_program", "pending_multiplier")},
                              "alternatives": [_market(x) for x in toks[1:]]},
        })
    return sorted(out, key=lambda r: r["ticker"])


def market_for(t: Dict[str, Any]) -> Dict[str, Any]:
    return t.get("solana_market") or {"available": False}


# ---------- wallet ----------

def wallet_balances(owner: str) -> Dict[str, Any]:
    """Tokenized-stock balances of a Solana wallet, read from its Token-2022 accounts. Holdings of the same stock from
    both issuers are combined into units of the token the index holds (scaled by each mint's multiplier)."""
    if not ADDR_RE.match(owner or ""):
        raise ValueError("Not a valid Solana address.")
    res = _rpc("getTokenAccountsByOwner", [owner, {"programId": TOKEN_2022}, {"encoding": "jsonParsed"}])
    toks = {r["mint"]: r for r in issuer_tokens()["tokens"]}
    primary = {s["ticker"]: s for s in stocks()}
    balances: Dict[str, float] = {}
    found = []
    for acc in (res or {}).get("value") or []:
        info = (((acc.get("account") or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
        t = toks.get(info.get("mint"))
        amt = info.get("tokenAmount") or {}
        raw = int(amt.get("amount") or 0)
        if not t or not raw:
            continue
        units = raw / (10 ** int(amt.get("decimals") or 0))
        if t.get("fair_value_usd") and units * t["fair_value_usd"] < 0.01:
            continue  # dust left behind by trades
        p = primary.get(t["ticker"])
        units_primary = units * (t["multiplier"] or 1) / ((p or {}).get("multiplier") or 1)
        balances[t["ticker"]] = balances.get(t["ticker"], 0.0) + units_primary
        found.append({"symbol": t["symbol"], "issuer": t["issuer_name"], "mint": t["mint"], "units": units,
                      "value_usd": round(units * t["fair_value_usd"], 2) if t.get("fair_value_usd") else None})
    return {"address": owner, "balances": balances, "tokens": found, "tokens_checked": len(toks),
            "rpc_errors": 0, "rpc": RPCS[0].split("?")[0], "network": "Solana mainnet"}


# ---------- execution: Jupiter ----------

def jupiter_quote(action: str, mint: str, decimals: Optional[int], usd: float, units: float) -> Dict[str, Any]:
    """What a trade would actually cost on chain right now, from Jupiter's router (read-only quote)."""
    key = (os.getenv("JUPITER_API_KEY") or "").strip()
    base = "https://api.jup.ag/swap/v1" if key else "https://lite-api.jup.ag/swap/v1"
    headers = {"x-api-key": key} if key else {}
    buy = action.upper() == "BUY"
    link = f"https://jup.ag/swap/USDC-{mint}" if buy else f"https://jup.ag/swap/{mint}-USDC"
    if decimals is None:
        return {"available": False, "swap_url": link}
    params = {"inputMint": USDC if buy else mint, "outputMint": mint if buy else USDC, "slippageBps": 50,
              "amount": int(round(usd * 1e6)) if buy else int(units * 10 ** decimals)}
    try:
        r = requests.get(f"{base}/quote", params=params, headers=headers, timeout=10)
        q = r.json()
        if r.status_code != 200 or "outAmount" not in q:
            return {"available": False, "swap_url": link, "error": str(q.get("error") or q.get("errorCode") or r.status_code)[:120]}
    except Exception as e:
        return {"available": False, "swap_url": link, "error": clean(e)}
    out = int(q["outAmount"])
    if buy:
        got = out / 10 ** decimals
        price = usd / got if got else None
    else:
        got = out / 1e6
        price = got / units if units else None
    venues = []
    for step in q.get("routePlan") or []:
        label = (step.get("swapInfo") or {}).get("label")
        if label and label not in venues:
            venues.append(label)
    return {"available": True, "price_impact_pct": round(float(q.get("priceImpactPct") or 0) * 100, 3),
            "effective_price_usd": round(price, 4) if price else None, "out_amount": round(got, 6),
            "out_symbol": "USDC" if not buy else None, "route": venues, "slippage_bps": 50, "swap_url": link,
            "source": "Jupiter"}


# A pool can look deep and still be thin near the current price (concentrated liquidity placed far away).
# "Tradable" on Solana therefore also means: Jupiter fills a $1,000 buy within this much price impact.
FILL_TEST_USD = 1_000.0
FILL_MAX_IMPACT_PCT = 2.0


def fill_check(mint: str, decimals: Optional[int], usd: float = FILL_TEST_USD) -> Dict[str, Any]:
    """Jupiter quote for a test buy, cached for 5 minutes."""
    key = f"fill:{mint}:{usd}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    q = jupiter_quote("BUY", mint, decimals, usd, 0)
    _cache[key] = (time.time(), q)
    return q


def fill_checks(tokens: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    with ThreadPoolExecutor(max_workers=6) as ex:
        return dict(zip([t["mint"] for t in tokens], ex.map(lambda t: fill_check(t["mint"], t.get("decimals")), tokens)))


# ---------- tracking ----------

def tracking(coin_id: str, ticker: str, multiplier: float, days: int = 30, pool: Optional[str] = None,
             mint: Optional[str] = None) -> Dict[str, Any]:
    """How closely the token followed its stock: the token's price at each US close vs close x multiplier.
    Prices from CoinGecko's coin history, or the deepest pool's hourly OHLCV when that is unavailable."""
    pts = coingecko.market_chart(coin_id, days)
    src = "Token price (CoinGecko, hourly)"
    if len(pts) < 24 and pool and mint:
        pts = coingecko.pool_ohlcv("solana", pool, mint, hours=24 * days)
        src = "Token price in its deepest pool (CoinGecko on-chain OHLCV, hourly)"
    h = market_data.history(ticker)
    if len(pts) < 24 or not h:
        return {"available": False}
    series = []
    for t, c in zip(h["t"], h["close"]):
        close_at = (t + 23400) * 1000  # daily bars are stamped at the open; the close is 6.5 hours later
        if close_at < pts[0][0] or close_at > pts[-1][0] + 3_600_000:
            continue
        near = min(pts, key=lambda p: abs(p[0] - close_at))
        if abs(near[0] - close_at) > 5_400_000:
            continue
        fair = c * multiplier
        series.append({"t": t, "token": round(near[1], 4), "fair": round(fair, 4), "dev_pct": round((near[1] / fair - 1) * 100, 3)})
    if len(series) < 5:
        return {"available": False}
    devs = [abs(s["dev_pct"]) for s in series]
    worst = max(series, key=lambda s: abs(s["dev_pct"]))
    return {"available": True, "days": len(series), "mean_abs_dev_pct": round(sum(devs) / len(devs), 3),
            "median_abs_dev_pct": round(statistics.median(devs), 3), "max_abs_dev_pct": round(abs(worst["dev_pct"]), 3),
            "worst_at": worst["t"], "worst_dev_pct": worst["dev_pct"], "series": series,
            "method": f"{src} at each US market close vs that close x today's multiplier."}
