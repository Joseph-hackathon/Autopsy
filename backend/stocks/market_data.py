"""Daily price history for the underlying equities, plus derived risk/return statistics."""
import math
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

import requests

from .universe import yahoo_symbol

_cache: Dict[str, Any] = {}
TTL = 3600
BENCHMARK = "SPY"


def history(ticker: str) -> Optional[Dict[str, Any]]:
    """1y of daily adjusted closes. Returns None when the source has no data."""
    hit = _cache.get(ticker)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    data = None
    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_symbol(ticker)}",
                         params={"range": "1y", "interval": "1d", "includeAdjustedClose": "true"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        res = (r.json().get("chart") or {}).get("result") or []
        if r.status_code == 200 and res:
            res = res[0]
            ts = res.get("timestamp") or []
            ind = res.get("indicators") or {}
            closes = ((ind.get("adjclose") or [{}])[0].get("adjclose")) or ((ind.get("quote") or [{}])[0].get("close")) or []
            pts = [(t, c) for t, c in zip(ts, closes) if c]
            if len(pts) >= 20:
                meta = res.get("meta") or {}
                data = {"t": [p[0] for p in pts], "close": [p[1] for p in pts],
                        "price": meta.get("regularMarketPrice") or pts[-1][1], "currency": meta.get("currency"),
                        "exchange": meta.get("fullExchangeName"), "as_of": pts[-1][0]}
    except Exception:
        data = None
    _cache[ticker] = (time.time(), data)
    return data


def histories(tickers: List[str]) -> Dict[str, Optional[Dict[str, Any]]]:
    with ThreadPoolExecutor(max_workers=16) as ex:
        return dict(zip(tickers, ex.map(history, tickers)))


def returns(h: Dict[str, Any]) -> Dict[int, float]:
    c, t = h["close"], h["t"]
    return {t[i]: c[i] / c[i - 1] - 1 for i in range(1, len(c)) if c[i - 1] > 0}


def stats(h: Optional[Dict[str, Any]], bench: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    if not h:
        return None
    c = h["close"]
    n = len(c)

    def ret(days):
        return (c[-1] / c[-1 - days] - 1) * 100 if n > days and c[-1 - days] > 0 else None

    r = list(returns(h).values())
    vol = (sum((x - sum(r) / len(r)) ** 2 for x in r) / (len(r) - 1)) ** 0.5 * math.sqrt(252) * 100 if len(r) > 2 else None
    peak, mdd = c[0], 0.0
    for x in c:
        peak = max(peak, x)
        mdd = min(mdd, x / peak - 1)
    hi = max(c)
    beta = None
    if bench:
        rb, ra = returns(bench), returns(h)
        common = sorted(set(ra) & set(rb))
        if len(common) > 30:
            xa, xb = [ra[d] for d in common], [rb[d] for d in common]
            mb, ma = sum(xb) / len(xb), sum(xa) / len(xa)
            var = sum((y - mb) ** 2 for y in xb)
            beta = sum((x - ma) * (y - mb) for x, y in zip(xa, xb)) / var if var else None
    r1y = (c[-1] / c[0] - 1) * 100
    return {
        "price": h["price"], "days": n,
        "ret_1m": ret(21), "ret_3m": ret(63), "ret_6m": ret(126), "ret_1y": r1y,
        "vol_1y": vol, "max_drawdown_1y": mdd * 100, "drawdown_from_high": (c[-1] / hi - 1) * 100,
        "sharpe_like": (r1y / vol) if vol else None, "beta": beta,
    }


# ---- live chart ranges (research sheet) ----
RANGES = {  # label -> (yahoo range, interval, cache seconds)
    "1D": ("1d", "5m", 30), "1W": ("5d", "30m", 120), "1M": ("1mo", "1d", 900),
    "3M": ("3mo", "1d", 1800), "1Y": ("1y", "1d", 3600), "5Y": ("5y", "1wk", 21600),
}
_chart_cache: Dict[str, Any] = {}


def chart(ticker: str, rng: str = "1D") -> Optional[Dict[str, Any]]:
    """Price series for one range with the live quote. Intraday ranges are cached briefly so they stay current."""
    rng = rng.upper() if rng and rng.upper() in RANGES else "1D"
    yr, interval, ttl = RANGES[rng]
    key = f"{ticker}:{rng}"
    hit = _chart_cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    data = None
    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_symbol(ticker)}",
                         params={"range": yr, "interval": interval, "includePrePost": "false"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        res = (r.json().get("chart") or {}).get("result") or []
        if r.status_code == 200 and res:
            res = res[0]
            meta = res.get("meta") or {}
            ts = res.get("timestamp") or []
            closes = ((res.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
            pts = [{"t": t, "close": round(c, 4)} for t, c in zip(ts, closes) if c is not None]
            price = meta.get("regularMarketPrice") or (pts[-1]["close"] if pts else None)
            # the baseline a trading app shows: previous close for 1D, first point of the range otherwise
            base = meta.get("chartPreviousClose") if rng == "1D" else (pts[0]["close"] if pts else None)
            if rng == "1D" and meta.get("previousClose"):
                base = meta.get("previousClose")
            if pts and price:
                if pts[-1]["close"] != price and rng in ("1D", "1W"):
                    pts.append({"t": meta.get("regularMarketTime") or pts[-1]["t"], "close": round(price, 4)})
                now = time.time()
                period = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
                open_now = bool(period) and period.get("start", 0) <= now <= period.get("end", 0)
                data = {"range": rng, "interval": interval, "points": pts, "price": price, "baseline": base,
                        "change": round(price - base, 4) if base else None,
                        "change_pct": round(100 * (price - base) / base, 2) if base else None,
                        "market_open": open_now, "as_of": meta.get("regularMarketTime"),
                        "currency": meta.get("currency"), "exchange": meta.get("fullExchangeName"),
                        "tz": meta.get("exchangeTimezoneName"),
                        "source": "Yahoo Finance chart (underlying stock)"}
    except Exception:
        data = None
    _chart_cache[key] = (time.time(), data)
    return data


# ---- batch quotes and profiles (used for fair value on chain and for sectors of names outside the Base map) ----
_quote_cache: Dict[str, Any] = {}
_profile_cache: Dict[str, Any] = {}


def quotes(tickers: List[str], ttl: int = 60) -> Dict[str, Dict[str, Any]]:
    """{ticker: {price, previous_close, as_of}} for many tickers, 20 per request (Yahoo spark)."""
    now = time.time()
    want = sorted({t for t in tickers if t})
    out = {t: _quote_cache[t][1] for t in want if t in _quote_cache and now - _quote_cache[t][0] < ttl}
    todo = [t for t in want if t not in out]

    def one(chunk: List[str]) -> Dict[str, Dict[str, Any]]:
        got: Dict[str, Dict[str, Any]] = {}
        try:
            r = requests.get("https://query1.finance.yahoo.com/v8/finance/spark",
                             params={"symbols": ",".join(yahoo_symbol(t) for t in chunk), "range": "1d", "interval": "1d"},
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            body = r.json() if r.status_code == 200 else {}
        except Exception:
            body = {}
        for t in chunk:
            row = body.get(yahoo_symbol(t)) or {}
            closes = [c for c in (row.get("close") or []) if c]
            if closes:
                got[t] = {"price": closes[-1], "previous_close": row.get("chartPreviousClose"),
                          "as_of": (row.get("timestamp") or [None])[-1]}
        return got

    with ThreadPoolExecutor(max_workers=8) as ex:
        for got in ex.map(one, [todo[i:i + 20] for i in range(0, len(todo), 20)]):
            for t, q in got.items():
                _quote_cache[t] = (now, q)
                out[t] = q
    return out


def us_market_open() -> bool:
    c = chart(BENCHMARK, "1D")
    return bool(c and c.get("market_open"))


# Yahoo sector / industry -> the sector groups the index uses
def _group(quote_type: str, sector: str, industry: str, name: str) -> str:
    s, i, n = (sector or "").lower(), (industry or "").lower(), (name or "").lower()
    if quote_type in ("ETF", "MUTUALFUND") or any(w in n for w in (" etf", " trust", " fund", "s&p 500", "nasdaq 100", "treasury")):
        if any(w in n for w in ("gold", "silver", "palladium", "platinum", "copper", "uranium", "oil", "commodity")):
            return "Commodities"
        return "Funds & ETFs"
    if "semiconductor" in i:
        return "Semiconductors"
    if i.startswith("software") or "information technology services" in i:
        return "Software & Cloud"
    if s == "technology":
        return "Technology Hardware"
    if s == "communication services":
        return "Internet & Media"
    if "auto" in i:
        return "Automotive & EV"
    if s == "consumer cyclical":
        return "Consumer Discretionary"
    if s == "consumer defensive":
        return "Consumer Staples"
    if s == "healthcare":
        return "Healthcare"
    if s == "financial services":
        return "Financials"
    if s == "industrials":
        return "Industrials & Space"
    if s in ("energy", "utilities"):
        return "Energy & Utilities"
    if s == "basic materials":
        return "Materials"
    if s == "real estate":
        return "Real Estate"
    return "Other"


def profiles(tickers: List[str]) -> Dict[str, Dict[str, Any]]:
    """{ticker: {group, sector, industry, name, type}} from Yahoo search, cached for a day."""
    now = time.time()

    def one(t: str) -> Dict[str, Any]:
        hit = _profile_cache.get(t)
        if hit and now - hit[0] < 86400:
            return hit[1]
        p: Dict[str, Any] = {}
        try:
            r = requests.get("https://query1.finance.yahoo.com/v1/finance/search",
                             params={"q": yahoo_symbol(t), "quotesCount": 3, "newsCount": 0},
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
            rows = (r.json().get("quotes") or []) if r.status_code == 200 else []
            q = next((x for x in rows if str(x.get("symbol", "")).upper() == yahoo_symbol(t).upper()), None)
            if q:
                p = {"type": q.get("quoteType"), "sector": q.get("sector"), "industry": q.get("industry"),
                     "name": q.get("longname") or q.get("shortname")}
                p["group"] = _group(p["type"] or "", p["sector"] or "", p["industry"] or "", p["name"] or "")
        except Exception:
            p = {}
        _profile_cache[t] = (now, p)
        return p

    with ThreadPoolExecutor(max_workers=16) as ex:
        return dict(zip(tickers, ex.map(one, tickers)))
