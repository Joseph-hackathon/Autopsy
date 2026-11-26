"""
Investable universe: Coinbase tokenized stocks on Base.

Source: Coinbase Tokenized Stocks API (read-only, no key)
https://docs.base.org/sdks/tokenized-stocks/overview
"""
import time
from typing import Any, Dict, List, Optional

import requests

API = "https://api.coinbase.com/v1/tokenized-stocks"
_cache: Dict[str, Any] = {}

# Static sector classification for the listed underlyings (Autopsy-maintained, broad GICS-style groups).
SECTORS = {
    "Semiconductors": "AMD NVDA ARM AVGO QCOM INTC MU MRVL LRCX SKHY SNDK WDC AAOI CBRS ADI ON",
    "Software & Cloud": "MSFT ORCL ADBE CRM NOW SNOW PLTR APP GTLB SAP INFY DUOL SOUN CRWV INTU U",
    "Internet & Media": "GOOGL META NFLX AMZN RDDT RBLX TTWO BIDU BILI PDD SE UBER DJT CMCSA DASH LYFT",
    "Technology Hardware": "AAPL SONY NOK ANET LITE QUBT HPQ IONQ ZBRA",
    "Automotive & EV": "TSLA RIVN NIO LI WRD HSAI",
    "Consumer Discretionary": "LULU MCD CMG WEN CAKE PTON GME AMC AEO BROS CHWY CROX GAP KSS ULTA VVV WW YUM",
    "Consumer Staples": "KO PM UL BUD ELF TAP",
    "Healthcare": "JNJ LLY MRK PFE NVO UNH MRNA NVAX HIMS BIIB GILD ISRG VRTX",
    "Financials": "BAC BRK.B SAN PYPL SOFI HOOD AFRM OPEN RKT",
    "Crypto-linked": "MSTR CRCL BMNR CIFR CLSK HUT MARA RIOT WULF",
    "Industrials & Space": "ASTS RKLB VRT HTZ SPCX AAL BA GE NDSN TKR",
    "Energy & Utilities": "VST BE FSLR PR",
    "Materials": "MP VALE BALL NEM",
    "Private / Pre-IPO": "ANT BIRD",
}
SECTOR_OF = {t: s for s, ts in SECTORS.items() for t in ts.split()}

# Underlyings with no public listing: no exchange price history exists.
PRIVATE = {"ANT", "SPCX", "BIRD"}


def underlying(symbol: str) -> str:
    """'NVDAc' -> 'NVDA', 'BRK.Bc' -> 'BRK.B'."""
    return symbol[:-1] if symbol.endswith("c") else symbol


def yahoo_symbol(ticker: str) -> str:
    return ticker.replace(".", "-")


def fetch_tokens(force: bool = False) -> List[Dict[str, Any]]:
    if not force and _cache.get("tokens") and time.time() - _cache["at"] < 600:
        return _cache["tokens"]
    tokens: List[Dict[str, Any]] = []
    page: Optional[str] = None
    for _ in range(10):
        params = {"page_size": 500, "include_zero_supply": "true"}
        if page:
            params["page_token"] = page
        r = requests.get(API, params=params, timeout=12)
        r.raise_for_status()
        body = r.json()
        tokens += body.get("tokens", [])
        page = body.get("next_page_token")
        if not page:
            break
    out = []
    for t in tokens:
        tk = underlying(t["symbol"])
        out.append({
            "symbol": t["symbol"], "ticker": tk, "name": t.get("name"), "contract_address": t.get("contract_address"),
            "decimals": t.get("decimals"), "icon_url": t.get("icon_url"), "isin": t.get("isin"),
            "total_supply": t.get("total_supply") or 0.0, "multiplier": t.get("multiplier") or 1.0,
            "paused_features": t.get("paused_features") or [], "nav_price": t.get("nav_price"),
            "nav_price_updated_at": t.get("nav_price_updated_at"), "first_mint_date": t.get("first_mint_date"),
            "sector": SECTOR_OF.get(tk, "Other"), "private": tk in PRIVATE,
        })
    _cache.update(tokens=out, at=time.time())
    return out
