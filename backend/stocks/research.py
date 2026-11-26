"""
Company research for Stock Autopsy: fundamentals, latest reported quarter, recent news,
and an evidence-cited research memo.

Sources (public Yahoo Finance endpoints): fundamentals-timeseries and search/news.
The memo cites [F#] (fundamental datapoints) and [N#] (news items); an AI memo that
cites anything else is discarded in favour of the deterministic memo.
"""
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import requests

from .universe import yahoo_symbol

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}
_cache: Dict[str, Any] = {}
TTL = 6 * 3600
TYPES = ["annualTotalRevenue", "annualNetIncome", "annualFreeCashFlow", "annualGrossProfit",
         "quarterlyTotalRevenue", "quarterlyNetIncome", "trailingPeRatio"]


def _cached(key, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


def _series(result: List[Dict[str, Any]], name: str) -> List[Dict[str, Any]]:
    for r in result:
        if name in r:
            return [{"date": x["asOfDate"], "value": (x.get("reportedValue") or {}).get("raw")}
                    for x in (r.get(name) or []) if x and (x.get("reportedValue") or {}).get("raw") is not None]
    return []


def fundamentals(ticker: str) -> Optional[Dict[str, Any]]:
    def load():
        try:
            r = requests.get(f"https://query2.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{yahoo_symbol(ticker)}",
                             params={"type": ",".join(TYPES), "period1": 1546300800, "period2": int(time.time())},
                             headers=UA, timeout=10)
            res = ((r.json().get("timeseries") or {}).get("result")) or []
        except Exception:
            return None
        rev = _series(res, "annualTotalRevenue")
        if not rev:
            return None
        ni, fcf, gp = _series(res, "annualNetIncome"), _series(res, "annualFreeCashFlow"), _series(res, "annualGrossProfit")
        qrev, qni, pe = _series(res, "quarterlyTotalRevenue"), _series(res, "quarterlyNetIncome"), _series(res, "trailingPeRatio")
        last = lambda s: s[-1]["value"] if s else None
        growth = (rev[-1]["value"] / rev[-2]["value"] - 1) * 100 if len(rev) >= 2 and rev[-2]["value"] else None
        rv = last(rev)
        q_growth = None
        if len(qrev) >= 5 and qrev[-5]["value"]:
            q_growth = (qrev[-1]["value"] / qrev[-5]["value"] - 1) * 100
        return {
            "fiscal_year_end": rev[-1]["date"], "revenue": rv, "revenue_growth_pct": growth,
            "net_income": last(ni), "net_margin_pct": (last(ni) / rv * 100) if rv and last(ni) is not None else None,
            "gross_margin_pct": (last(gp) / rv * 100) if rv and last(gp) is not None else None,
            "free_cash_flow": last(fcf), "fcf_margin_pct": (last(fcf) / rv * 100) if rv and last(fcf) is not None else None,
            "pe_ttm": last(pe), "pe_as_of": pe[-1]["date"] if pe else None,
            "latest_quarter": qrev[-1]["date"] if qrev else None, "latest_quarter_revenue": last(qrev),
            "latest_quarter_net_income": last(qni), "quarterly_revenue_yoy_pct": q_growth,
            "revenue_history": rev[-5:], "source": "Yahoo Finance fundamentals-timeseries",
        }
    return _cached(f"f:{ticker}", load)


def news(ticker: str, n: int = 6) -> List[Dict[str, Any]]:
    def load():
        try:
            r = requests.get("https://query1.finance.yahoo.com/v1/finance/search",
                             params={"q": yahoo_symbol(ticker), "quotesCount": 0, "newsCount": n}, headers=UA, timeout=10)
            items = r.json().get("news") or []
        except Exception:
            return []
        out = []
        for it in items[:n]:
            ts = it.get("providerPublishTime")
            out.append({"title": it.get("title"), "publisher": it.get("publisher"), "url": it.get("link"),
                        "published_at": datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if ts else None,
                        "related": it.get("relatedTickers") or []})
        return out
    return _cached(f"n:{ticker}", load)


def fundamentals_many(tickers: List[str]) -> Dict[str, Optional[Dict[str, Any]]]:
    with ThreadPoolExecutor(max_workers=12) as ex:
        return dict(zip(tickers, ex.map(fundamentals, tickers)))


def fundamental_flags(f: Optional[Dict[str, Any]]) -> List[Dict[str, str]]:
    if not f:
        return []
    out = []
    if f.get("net_margin_pct") is not None and f["net_margin_pct"] < 0:
        out.append({"flag": "UNPROFITABLE", "detail": f"net margin {f['net_margin_pct']:.1f}% (FY to {f['fiscal_year_end']})"})
    if f.get("revenue_growth_pct") is not None and f["revenue_growth_pct"] < -5:
        out.append({"flag": "REVENUE DECLINE", "detail": f"revenue {f['revenue_growth_pct']:+.1f}% year over year"})
    if f.get("fcf_margin_pct") is not None and f["fcf_margin_pct"] < 0:
        out.append({"flag": "CASH BURN", "detail": f"free-cash-flow margin {f['fcf_margin_pct']:.1f}%"})
    return out


def _evidence(f, items) -> List[Dict[str, Any]]:
    ev = []
    if f:
        pairs = [("Revenue (FY)", f["revenue"], f["fiscal_year_end"]), ("Revenue growth YoY %", f["revenue_growth_pct"], f["fiscal_year_end"]),
                 ("Net margin %", f["net_margin_pct"], f["fiscal_year_end"]), ("Free-cash-flow margin %", f["fcf_margin_pct"], f["fiscal_year_end"]),
                 ("P/E (TTM)", f["pe_ttm"], f["pe_as_of"]), ("Latest quarter revenue YoY %", f["quarterly_revenue_yoy_pct"], f["latest_quarter"])]
        for label, v, d in pairs:
            if v is not None:
                ev.append({"id": f"F{len(ev) + 1}", "kind": "fundamental", "label": label, "value": round(v, 2), "as_of": d, "source": f["source"]})
    for i, it in enumerate(items, 1):
        ev.append({"id": f"N{i}", "kind": "news", "label": it["title"], "as_of": it["published_at"], "source": it["publisher"], "url": it["url"]})
    return ev


def memo(ticker: str, name: str, stats: Optional[Dict[str, Any]], f, items) -> Dict[str, Any]:
    ev = _evidence(f, items)
    valid = {e["id"] for e in ev}
    key = os.getenv("OPENAI_API_KEY")
    if key and ev:
        brief = "\n".join(f"[{e['id']}] {e['label']}: {e.get('value', '')} (as of {e['as_of']}, {e['source']})" for e in ev)
        px = json.dumps({k: (round(v, 2) if isinstance(v, float) else v) for k, v in (stats or {}).items()})
        prompt = ("You write a short equity research memo for an index builder. Use ONLY the evidence given. Cite [F#]/[N#] after every "
                  "factual sentence. No price targets, no buy/sell advice. Prefix opinions with 'Interpretation:'. Return JSON "
                  '{"summary": str, "strengths": [str], "risks": [str]}. 3 strengths and 3 risks max.')
        try:
            r = requests.post("https://api.openai.com/v1/chat/completions", timeout=30, headers={"Authorization": f"Bearer {key}"},
                              json={"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "temperature": 0.2,
                                    "response_format": {"type": "json_object"},
                                    "messages": [{"role": "system", "content": prompt},
                                                 {"role": "user", "content": f"{name} ({ticker}). Price stats: {px}\nEvidence:\n{brief}"}]})
            m = json.loads(r.json()["choices"][0]["message"]["content"]) if r.status_code == 200 else None
            if m and not ({c for c in re.findall(r"\[([FN]\d+)\]", json.dumps(m))} - valid):
                return {"mode": "ai", "memo": m, "evidence": ev}
        except Exception:
            pass
    # Deterministic memo (citations looked up by label so they always point at the right datapoint)
    ref = {e["label"]: e["id"] for e in ev}
    c = lambda label: f" [{ref[label]}]" if label in ref else ""
    strengths, risks = [], []
    if f:
        if (f.get("revenue_growth_pct") or 0) > 10:
            strengths.append(f"Revenue grew {f['revenue_growth_pct']:.1f}% in the last fiscal year{c('Revenue growth YoY %')}.")
        elif f.get("revenue_growth_pct") is not None and f["revenue_growth_pct"] < 0:
            risks.append(f"Revenue fell {abs(f['revenue_growth_pct']):.1f}% in the last fiscal year{c('Revenue growth YoY %')}.")
        if f.get("net_margin_pct") is not None:
            (strengths if f["net_margin_pct"] > 15 else risks if f["net_margin_pct"] < 0 else strengths).append(
                f"Net margin is {f['net_margin_pct']:.1f}%{c('Net margin %')}.")
    if stats:
        if (stats.get("drawdown_from_high") or 0) <= -30:
            risks.append(f"Shares trade {abs(stats['drawdown_from_high']):.0f}% below their 1-year high.")
        if (stats.get("vol_1y") or 0) >= 60:
            risks.append(f"Annualised volatility is {stats['vol_1y']:.0f}%.")
    summary = f"{name}: " + (f"FY revenue ${f['revenue'] / 1e9:.1f}B{c('Revenue (FY)')}" if f and f.get("revenue") else "no reported fundamentals available") + \
              (f", {len(items)} recent news items" if items else "") + "."
    return {"mode": "deterministic", "memo": {"summary": summary, "strengths": strengths[:3], "risks": risks[:3]}, "evidence": ev}
