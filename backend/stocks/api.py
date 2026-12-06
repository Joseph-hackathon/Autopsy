"""Stock Autopsy HTTP routes (mounted under /api/stocks)."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import basestonk, index_builder, market_data, portfolio, research, strategy
from .universe import SECTORS, fetch_tokens

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


class ParseRequest(BaseModel):
    instructions: str = Field(..., min_length=3, max_length=2000)


class BuildRequest(BaseModel):
    instructions: Optional[str] = Field(None, max_length=2000)
    constraints: Optional[Dict[str, Any]] = None


class PortfolioRequest(BaseModel):
    address: Optional[str] = None
    holdings: Optional[Dict[str, float]] = None
    cash_usd: float = Field(0.0, ge=0)
    target: Optional[Dict[str, Any]] = None
    drift_threshold_pct: float = Field(5.0, gt=0, le=50)


@router.get("/universe")
def universe():
    try:
        tokens = fetch_tokens()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Coinbase Tokenized Stocks API unavailable: {str(e)[:120]}")
    return {"count": len(tokens), "sectors": list(SECTORS), "tokens": tokens,
            "source": "https://api.coinbase.com/v1/tokenized-stocks", "network": "Base (8453)"}


@router.get("/quote/{ticker}")
def quote(ticker: str):
    t = next((x for x in fetch_tokens() if x["ticker"].upper() == ticker.upper() or x["symbol"].upper() == ticker.upper()), None)
    if not t:
        raise HTTPException(status_code=404, detail="Not a Base tokenized stock.")
    h = market_data.history(t["ticker"])
    bench = market_data.history(market_data.BENCHMARK)
    st = market_data.stats(h, bench) if h else None
    return {"token": t, "stats": st, "flags": index_builder.forensic_flags(st) if st else [],
            "series": [{"t": a, "close": b} for a, b in zip(h["t"], h["close"])][::3] if h else []}


@router.get("/chart/{ticker}")
def price_chart(ticker: str, range: str = "1D"):
    t = next((x for x in fetch_tokens() if x["ticker"].upper() == ticker.upper() or x["symbol"].upper() == ticker.upper()), None)
    if not t:
        raise HTTPException(status_code=404, detail="Not a Base tokenized stock.")
    c = market_data.chart(t["ticker"], range)
    if not c:
        raise HTTPException(status_code=502, detail="Price data is unavailable right now.")
    return c


@router.get("/research/{ticker}")
def research_note(ticker: str):
    t = next((x for x in fetch_tokens() if x["ticker"].upper() == ticker.upper() or x["symbol"].upper() == ticker.upper()), None)
    if not t:
        raise HTTPException(status_code=404, detail="Not a Base tokenized stock.")
    h = market_data.history(t["ticker"])
    st = market_data.stats(h, market_data.history(market_data.BENCHMARK)) if h else None
    f = research.fundamentals(t["ticker"])
    items = research.news(t["ticker"])
    m = research.memo(t["ticker"], t["name"], st, f, items)
    onchain = basestonk.market_for(t["ticker"], t["contract_address"], launches=basestonk.launch_counts())
    return {"token": t, "stats": st, "fundamentals": f, "news": items, "base_market": onchain, "flags": index_builder.forensic_flags(st) + research.fundamental_flags(f) if st else research.fundamental_flags(f),
            "memo": m, "series": [{"t": a, "close": b} for a, b in zip(h["t"], h["close"])][::3] if h else []}


@router.post("/strategy/parse")
def parse(req: ParseRequest):
    return strategy.parse_with_ai(req.instructions, fetch_tokens())


@router.post("/index/build")
def build(req: BuildRequest):
    if req.constraints:
        c = strategy.validate({**strategy.DEFAULTS, **req.constraints}, [])
    elif req.instructions:
        c = strategy.parse_with_ai(req.instructions, fetch_tokens())
    else:
        c = strategy.validate(dict(strategy.DEFAULTS), [])
    out = index_builder.build(c)
    if "error" in out:
        raise HTTPException(status_code=400, detail=out["error"])
    return out


@router.post("/portfolio")
def analyze_portfolio(req: PortfolioRequest):
    wallet = None
    holdings = dict(req.holdings or {})
    if req.address:
        try:
            wallet = portfolio.wallet_balances(req.address)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Base RPC unavailable: {str(e)[:120]}")
        for k, v in wallet["balances"].items():
            holdings[k] = holdings.get(k, 0) + v
    holdings = {k.upper().removesuffix("C") if k.endswith(("c", "C")) and k[:-1].upper() in {t["ticker"] for t in fetch_tokens()} else k.upper(): v
                for k, v in holdings.items() if v and v > 0}
    if not holdings and not req.cash_usd:
        return {"wallet": wallet, "empty": True,
                "message": "No Base tokenized-stock balances found." if wallet else "Add holdings or connect a wallet."}
    out = portfolio.analyze(holdings, req.target, req.cash_usd, req.drift_threshold_pct)
    out["wallet"] = wallet
    return out
