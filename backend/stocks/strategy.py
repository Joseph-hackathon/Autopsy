"""
Natural-language investment instructions -> validated index constraints.

A deterministic parser always runs. When OPENAI_API_KEY is set, the model may
fill in what the parser missed, but every field is re-validated against the
same bounds and the known universe, and explicit numbers from the parser win.
"""
import json
import os
import re
from typing import Any, Dict, List, Optional

import requests

from .universe import SECTORS

SECTOR_ALIASES = {
    "Semiconductors": ["semiconductor", "semis", "chip", "chips", "gpu"],
    "Software & Cloud": ["software", "cloud", "saas", "enterprise software"],
    "Internet & Media": ["internet", "media", "social media", "streaming", "e-commerce", "ecommerce", "gaming"],
    "Technology Hardware": ["hardware", "devices", "networking"],
    "Automotive & EV": ["ev", "evs", "electric vehicle", "electric vehicles", "auto", "autos", "automotive", "cars"],
    "Consumer Discretionary": ["consumer discretionary", "retail", "restaurants", "apparel"],
    "Consumer Staples": ["staples", "consumer staples", "beverages"],
    "Healthcare": ["healthcare", "health care", "pharma", "pharmaceutical", "biotech", "drug", "drugs"],
    "Financials": ["financials", "financial", "banks", "bank", "fintech", "insurance"],
    "Crypto-linked": ["crypto", "bitcoin", "crypto-linked", "digital asset"],
    "Industrials & Space": ["industrials", "space", "aerospace", "defense"],
    "Energy & Utilities": ["energy", "utilities", "power", "nuclear"],
    "Materials": ["materials", "mining", "rare earth", "metals"],
    "Private / Pre-IPO": ["private", "pre-ipo", "private companies"],
    # groups that exist only among Solana's tokens (xStocks and Ondo list funds and commodities too)
    "Funds & ETFs": ["etf", "etfs", "index fund", "index funds", "funds"],
    "Commodities": ["commodities", "commodity", "gold", "silver", "precious metals"],
    "Real Estate": ["real estate", "reit", "reits"],
}
ALL_SECTORS = list(SECTORS) + [k for k in SECTOR_ALIASES if k not in SECTORS] + ["Other"]
THEMES = {"ai": ["NVDA", "AMD", "AVGO", "MSFT", "GOOGL", "META", "PLTR", "ORCL", "ARM", "MU", "CRWV", "SNOW", "NOW", "ANET",
                 "SOUN", "MRVL", "SKHY", "CBRS", "VRT", "ANT", "APP"],
          "big tech": ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA", "NFLX"],
          "magnificent 7": ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA"],
          "tobacco": ["PM"], "alcohol": ["BUD", "TAP"], "bitcoin miners": ["MARA", "RIOT", "CLSK", "CIFR", "HUT", "WULF"],
          "chinese": ["BIDU", "BILI", "PDD", "NIO", "LI", "WRD", "HSAI"], "meme": ["GME", "AMC", "DJT"],
          "dividend": ["KO", "PM", "JNJ", "MRK", "PFE", "BAC", "UL", "BUD", "MCD", "SAN"]}

DEFAULTS = {"holdings": 10, "max_weight_pct": 20.0, "max_sector_pct": 100.0, "cash_reserve_pct": 0.0,
            "weighting": "inverse_volatility", "risk_profile": "balanced", "include_sectors": [], "exclude_sectors": [],
            "include_tickers": [], "exclude_tickers": [], "themes": [], "max_volatility_pct": None,
            "require_base_market": False, "network": "base", "max_premium_pct": None}
NETWORKS = ("base", "solana")
# "only stocks I can actually trade on chain": a real DEX pool on the chosen network
# (Base: BaseStonk's pair registry; Solana: CoinGecko on-chain liquidity)
BASE_MARKET = (r"(?:tradable|tradeable|trades?|traded|liquid|buyable)\s+on[\s-]*(?:base|solana|chain)\b"
               r"|on[\s-]*chain\s+(?:liquidity|markets?|pools?)|dex\s+(?:liquidity|markets?|pools?)"
               r"|(?:base|solana|on[\s-]*chain)\s+(?:dex\s+)?(?:liquidity|markets?|pools?)")
# "within 1% of fair value", "premium under 0.5%": skip tokens trading far from the stock they track
PREMIUM = (r"(?:premium|discount|gap|deviation|spread)[^.%\d]{0,25}?(?:under|below|less than|within|at most|max(?:imum)?|<)\s*"
           r"(\d{1,2}(?:\.\d+)?)\s*%"
           r"|within\s+(\d{1,2}(?:\.\d+)?)\s*%\s+of\s+(?:fair\s+value|the\s+(?:stock|underlying)|nav)")


def _num(pattern: str, text: str) -> Optional[float]:
    m = re.search(pattern, text)
    return float(m.group(1)) if m else None


def _match_sectors(fragment: str) -> List[str]:
    out = []
    for sector, words in SECTOR_ALIASES.items():
        if any(re.search(rf"\b{re.escape(w)}\b", fragment) for w in words):
            out.append(sector)
    return out


def _match_tickers(fragment: str, universe: List[Dict[str, Any]]) -> List[str]:
    out = []
    for t in universe:
        tk = t["ticker"]
        first = (t.get("name") or "").split(" ")[0].strip(",.").lower()
        if re.search(rf"(?<![A-Za-z]){re.escape(tk)}(?![A-Za-z])", fragment.upper()) and len(tk) >= 2:
            out.append(tk)
        elif len(first) >= 4 and re.search(rf"\b{re.escape(first)}\b", fragment):
            out.append(tk)
    return sorted(set(out))


def parse(text: str, universe: List[Dict[str, Any]]) -> Dict[str, Any]:
    t = (text or "").lower()
    c = json.loads(json.dumps(DEFAULTS))
    notes = []

    n = _num(r"\b(\d{1,2})\s*-?\s*(?:stocks?|holdings?|names?|companies|positions?)\b", t)
    if n:
        c["holdings"] = int(n)
        c["holdings_explicit"] = True
    POS = r"(?:stock|stocks|position|positions|holding|holdings|name|names|company|companies|share|shares|ticker|tickers)"
    LIM = r"(?:max(?:imum)?|cap(?:ped)?|no more than|not more than|at most|up to|limit(?:ed)?|ceiling of|never more than)"
    w = _num(LIM + r"[^.%\d]{0,30}?(\d{1,2}(?:\.\d+)?)\s*%\s*(?:per|in any one|in any|of any|each|for any|in a single|for each|on any|on each)?\s*(?:single\s+)?" + POS, t) \
        or _num(r"(\d{1,2}(?:\.\d+)?)\s*%\s*(?:max(?:imum)?|cap|limit)\s*(?:per|each|for each|on each)", t) \
        or _num(LIM + r"\s+(?:each|any|every|a|one|single|per)\s+(?:single\s+)?" + POS + r"\s+(?:at|to|of)?\s*(\d{1,2}(?:\.\d+)?)\s*%", t) \
        or _num(r"(?:each|every|any|one|single|no)\s+" + POS + r"\s+(?:above|over|more than|exceeding|beyond|at most|max(?:imum)?|capped at|limited to|under|below)\s*(\d{1,2}(?:\.\d+)?)\s*%", t) \
        or _num(LIM + r"[^.%\d]{0,20}?(\d{1,2}(?:\.\d+)?)\s*%\s*(?:each|apiece|per name|per pick)", t) \
        or _num(r"(\d{1,2}(?:\.\d+)?)\s*%\s*(?:each|apiece)\b", t)
    if w is None:
        # a bare "max 15%" that is not about sectors, cash or volatility is a per-stock cap
        m = re.search(LIM + r"[^.%\d]{0,15}?(\d{1,2}(?:\.\d+)?)\s*%(?!\s*(?:in\s+|per\s+|for\s+|of\s+)?(?:any\s+|each\s+|a\s+|one\s+|single\s+)?(?:sector|industry|cash|vol))", t)
        if m and not re.search(r"sector|industry", t[m.end():m.end() + 25]):
            w = float(m.group(1))
    if w:
        c["max_weight_pct"] = w
    s = _num(r"(?:max(?:imum)?|cap|no more than|at most|up to|limit)[^.%\d]{0,30}?(\d{1,3}(?:\.\d+)?)\s*%\s*(?:in|per|for)?\s*(?:any|each|a|one|single)?\s*sector", t)
    s = s or _num(r"(\d{1,3}(?:\.\d+)?)\s*%\s*(?:max(?:imum)?|cap|limit)\s*(?:per|in any|for any|for each|on any|each|in a)\s*(?:single\s+)?(?:sector|industry)", t) \
        or _num(r"(?:each|every|any|no|one)\s+(?:sector|industry)\s+(?:above|over|more than|exceeding|at most|max(?:imum)?|capped at|limited to|under|below)\s*(\d{1,3}(?:\.\d+)?)\s*%", t)
    if s:
        c["max_sector_pct"] = s
    cash = _num(r"(\d{1,2}(?:\.\d+)?)\s*%\s*(?:in\s+)?cash", t) or _num(r"cash(?:\s+reserve|\s+buffer)?\s*(?:of|at|:)?\s*(\d{1,2}(?:\.\d+)?)\s*%", t)
    if cash is not None:
        c["cash_reserve_pct"] = cash
    mv = _num(r"(?:volatility|vol)\s*(?:below|under|less than|<)\s*(\d{1,3})\s*%", t)
    if mv:
        c["max_volatility_pct"] = mv

    if re.search(BASE_MARKET, t):
        c["require_base_market"] = True
    if re.search(r"\bsolana\b|\bxstocks?\b|\bondo\b", t):
        c["network"] = "solana"
    pm = re.search(PREMIUM, t)
    if pm:
        c["max_premium_pct"] = float(pm.group(1) or pm.group(2))

    if re.search(r"equal[\s-]*weight", t):
        c["weighting"] = "equal"
    elif re.search(r"momentum|score[\s-]*weight|conviction", t):
        c["weighting"] = "score"
    elif re.search(r"inverse[\s-]*vol|risk[\s-]*parity|low[\s-]*vol", t):
        c["weighting"] = "inverse_volatility"

    if re.search(r"conservative|low[\s-]*risk|defensive|safe", t):
        c["risk_profile"] = "conservative"
    elif re.search(r"aggressive|high[\s-]*risk|growth|high[\s-]*beta", t):
        c["risk_profile"] = "aggressive"

    # Clause-based polarity: split on punctuation and connectives, then read each clause's leading verb.
    EXCL = r"^(?:and\s+|but\s+|also\s+|please\s+)*(?:exclude|excluding|avoid|avoiding|without|except|no|not|skip|ban|remove|drop)\b"
    INCL = r"^(?:and\s+|but\s+|also\s+|please\s+)*(?:include|including|must (?:hold|own|have)|add|plus|with|hold|own)\b"
    clauses = [x.strip() for x in re.split(r"[.;,]|\bbut\b|\bwhile\b|\bthen\b", t) if x.strip()]
    for cl in clauses:
        if re.search(EXCL, cl):
            c["exclude_sectors"] += _match_sectors(cl)
            c["exclude_tickers"] += _match_tickers(cl, universe)
            for theme, members in THEMES.items():
                if re.search(rf"\b{re.escape(theme)}\b", cl):
                    c["exclude_tickers"] += [m for m in members if theme not in ("ai", "big tech", "magnificent 7", "dividend")]
        elif re.search(INCL, cl):
            c["include_tickers"] += _match_tickers(cl, universe)
            c["include_sectors"] += _match_sectors(cl)
        else:
            c["include_sectors"] += _match_sectors(cl)
            for theme in THEMES:
                if re.search(rf"\b{re.escape(theme)}\b", cl) and theme not in ("tobacco", "alcohol"):
                    c["themes"].append(theme)
    c["include_sectors"] = [x for x in c["include_sectors"] if x not in c["exclude_sectors"]]
    c["include_tickers"] = [x for x in c["include_tickers"] if x not in c["exclude_tickers"]]
    c["themes"] = sorted(set(c["themes"]))

    if c["risk_profile"] == "aggressive" and not re.search(r"equal[\s-]*weight|inverse[\s-]*vol|risk[\s-]*parity|low[\s-]*vol", t):
        c["weighting"] = "score"
    c["include_sectors"] = sorted(set(c["include_sectors"]))
    c["exclude_sectors"] = sorted(set(c["exclude_sectors"]))
    c["include_tickers"] = sorted(set(c["include_tickers"]))
    c["exclude_tickers"] = sorted(set(c["exclude_tickers"]))
    return validate(c, notes)


def validate(c: Dict[str, Any], notes: Optional[List[str]] = None) -> Dict[str, Any]:
    notes = notes if notes is not None else []
    c["holdings"] = int(min(30, max(3, c.get("holdings") or 10)))
    c["max_weight_pct"] = float(min(100, max(1, c.get("max_weight_pct") or 20)))
    c["max_sector_pct"] = float(min(100, max(5, c.get("max_sector_pct") or 100)))
    c["cash_reserve_pct"] = float(min(90, max(0, c.get("cash_reserve_pct") or 0)))
    if c["weighting"] not in ("equal", "inverse_volatility", "score"):
        c["weighting"] = "inverse_volatility"
    if c["risk_profile"] not in ("conservative", "balanced", "aggressive"):
        c["risk_profile"] = "balanced"
    for k in ("include_sectors", "exclude_sectors"):
        c[k] = [s for s in c.get(k, []) if s in ALL_SECTORS]
    investable = 100 - c["cash_reserve_pct"]
    if c["max_weight_pct"] * c["holdings"] < investable:
        need = int(-(-investable // c["max_weight_pct"]))
        notes.append(f"{c['holdings']} holdings x {c['max_weight_pct']}% cap cannot reach {investable:.0f}% invested; holdings raised to {need}.")
        c["holdings"] = min(30, need)
    c["require_base_market"] = bool(c.get("require_base_market"))
    c["holdings_explicit"] = bool(c.get("holdings_explicit"))
    c["network"] = c.get("network") if c.get("network") in NETWORKS else "base"
    mp = c.get("max_premium_pct")
    c["max_premium_pct"] = float(min(25, max(0.1, mp))) if isinstance(mp, (int, float)) and mp > 0 else None
    c["notes"] = notes
    return c


def parse_with_ai(text: str, universe: List[Dict[str, Any]]) -> Dict[str, Any]:
    base = parse(text, universe)
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        base["parser"] = "deterministic"
        return base
    sectors = ALL_SECTORS
    tickers = sorted({u["ticker"] for u in universe})
    prompt = ("Extract index-construction constraints from the user's instruction. Return JSON with keys: holdings (int), "
              "max_weight_pct, max_sector_pct, cash_reserve_pct (numbers), weighting (equal|inverse_volatility|score), "
              "risk_profile (conservative|balanced|aggressive), include_sectors, exclude_sectors (subset of "
              f"{sectors}), include_tickers, exclude_tickers (subset of {tickers}). Omit anything not stated.")
    try:
        r = requests.post("https://api.openai.com/v1/chat/completions", timeout=25,
                          headers={"Authorization": f"Bearer {key}"},
                          json={"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "temperature": 0,
                                "response_format": {"type": "json_object"},
                                "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}]})
        ai = json.loads(r.json()["choices"][0]["message"]["content"]) if r.status_code == 200 else {}
    except Exception:
        ai = {}
    merged = dict(base)
    for k in ("include_sectors", "exclude_sectors"):
        merged[k] = sorted(set(base[k]) | {s for s in ai.get(k, []) if s in ALL_SECTORS})
    for k in ("include_tickers", "exclude_tickers"):
        merged[k] = sorted(set(base[k]) | {s.upper() for s in ai.get(k, []) if s.upper() in tickers})
    merged["include_tickers"] = [x for x in merged["include_tickers"] if x not in merged["exclude_tickers"]]
    merged["include_sectors"] = [x for x in merged["include_sectors"] if x not in merged["exclude_sectors"]]
    for k in ("holdings", "max_weight_pct", "max_sector_pct", "cash_reserve_pct", "weighting", "risk_profile"):
        if base.get(k) == DEFAULTS.get(k) and ai.get(k) is not None:  # parser found nothing explicit
            merged[k] = ai[k]
    out = validate(merged, base.get("notes", []))
    out["parser"] = "deterministic + AI (validated)" if ai else "deterministic (AI unavailable)"
    return out
