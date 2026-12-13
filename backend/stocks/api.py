"""Stock Autopsy HTTP routes (mounted under /api/stocks). Every route takes network=base (default) or network=solana."""
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import basestonk, coingecko, index_builder, market_data, portfolio, research, solana, strategy, tape
from .universe import SECTORS, fetch_tokens
from .redact import clean

router = APIRouter(prefix="/api/stocks", tags=["stocks"])
NETWORKS = strategy.NETWORKS
SUFFIX = {"base": ("c",), "solana": ("x", "on")}


class ParseRequest(BaseModel):
    instructions: str = Field(..., min_length=3, max_length=2000)
    network: Optional[str] = None


class BuildRequest(BaseModel):
    instructions: Optional[str] = Field(None, max_length=2000)
    constraints: Optional[Dict[str, Any]] = None
    network: Optional[str] = None


class PortfolioRequest(BaseModel):
    address: Optional[str] = None
    holdings: Optional[Dict[str, float]] = None
    cash_usd: float = Field(0.0, ge=0)
    target: Optional[Dict[str, Any]] = None
    drift_threshold_pct: float = Field(5.0, gt=0, le=50)
    network: Optional[str] = None


def _net(network: Optional[str]) -> str:
    n = (network or "base").lower()
    if n not in NETWORKS:
        raise HTTPException(status_code=400, detail="network must be base or solana")
    return n


def _tokens(net: str) -> List[Dict[str, Any]]:
    try:
        return solana.stocks() if net == "solana" else fetch_tokens()
    except Exception as e:
        src = "CoinGecko / Solana RPC" if net == "solana" else "Coinbase Tokenized Stocks API"
        raise HTTPException(status_code=502, detail=f"{src} unavailable: {clean(e)}")


def _find(net: str, ticker: str) -> Dict[str, Any]:
    t = next((x for x in _tokens(net) if x["ticker"].upper() == ticker.upper() or x["symbol"].upper() == ticker.upper()), None)
    if not t:
        raise HTTPException(status_code=404, detail=f"Not a tokenized stock on {index_builder.NETWORK_NAME[net]}.")
    return t


def _ticker(net: str, k: str, known: set) -> str:
    """'NVDAc' / 'NVDAx' / 'NVDAon' / 'nvda' -> 'NVDA'."""
    up = k.upper()
    if up in known:
        return up
    for suf in SUFFIX[net]:
        if k.lower().endswith(suf) and up[: -len(suf)] in known:
            return up[: -len(suf)]
    return up


@router.get("/universe")
def universe(network: Optional[str] = None):
    net = _net(network)
    tokens = _tokens(net)
    present = {t["sector"] for t in tokens}
    sectors = [s for s in SECTORS if s in present] + sorted(present - set(SECTORS))
    if net == "solana":
        meta = solana.issuer_tokens()
        return {"count": len(tokens), "tokens_total": len(meta["tokens"]), "sectors": sectors, "tokens": tokens,
                "issuers": [{"key": k, "name": v["name"], "by": v["by"], "site": v["site"]} for k, v in solana.ISSUERS.items()],
                "source": coingecko.source() + " + Solana RPC", "network": "Solana mainnet"}
    return {"count": len(tokens), "sectors": sectors, "tokens": tokens,
            "source": "https://api.coinbase.com/v1/tokenized-stocks", "network": "Base (8453)"}


@router.get("/market")
def market(network: Optional[str] = None):
    """The on-chain stock market: liquidity, premiums to fair value, issuer split, issuer controls, and plain-language insights."""
    net = _net(network)
    try:
        return tape.solana_market() if net == "solana" else tape.base_market()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Market data unavailable: {clean(e)}")


@router.get("/quote/{ticker}")
def quote(ticker: str, network: Optional[str] = None):
    t = _find(_net(network), ticker)
    h = market_data.history(t["ticker"])
    bench = market_data.history(market_data.BENCHMARK)
    st = market_data.stats(h, bench) if h else None
    return {"token": t, "stats": st, "flags": index_builder.forensic_flags(st) if st else [],
            "series": [{"t": a, "close": b} for a, b in zip(h["t"], h["close"])][::3] if h else []}


@router.get("/chart/{ticker}")
def price_chart(ticker: str, range: str = "1D", network: Optional[str] = None):
    t = _find(_net(network), ticker)
    c = market_data.chart(t["ticker"], range)
    if not c:
        raise HTTPException(status_code=502, detail="Price data is unavailable right now.")
    return c


def _solana_detail(t: Dict[str, Any]) -> Dict[str, Any]:
    """Everything on chain about one stock on Solana: each issuer's token, its pools, and how well it has tracked the stock."""
    toks = sorted([r for r in solana.issuer_tokens()["tokens"] if r["ticker"] == t["ticker"]], key=lambda r: -(r["liquidity_usd"] or 0))
    primary = toks[0] if toks else None
    tokens = []
    for r in toks:
        s = r.get("state") or {}
        tokens.append({**{k: r.get(k) for k in ("symbol", "issuer", "issuer_name", "mint", "liquidity_usd", "volume_24h_usd", "dex_price_usd",
                                                  "fair_value_usd", "premium_pct", "multiplier", "depth", "has_dex_market", "solscan",
                                                  "supply", "coingecko_id")},
                       "controls": {k: s.get(k) for k in ("pausable", "paused", "permanent_delegate", "freeze_authority", "mint_authority",
                                                          "token_program", "pending_multiplier")}})
    out: Dict[str, Any] = {"source": coingecko.source() + " on-chain + Solana RPC", "tokens": tokens, "held": primary["symbol"] if primary else None,
                           "pools": [], "tracking": {"available": False}}
    if primary:
        out["pools"] = coingecko.token_pools("solana", primary["mint"]) if primary["has_dex_market"] else []
        deepest = next((p["address"] for p in out["pools"] if p.get("address")), None)
        out["tracking"] = solana.tracking(primary["coingecko_id"], t["ticker"], primary["multiplier"] or 1,
                                          pool=deepest, mint=primary["mint"])
    return out


@router.get("/research/{ticker}")
def research_note(ticker: str, network: Optional[str] = None):
    net = _net(network)
    t = _find(net, ticker)
    with ThreadPoolExecutor(max_workers=5) as ex:  # independent sources, fetched side by side
        f_h = ex.submit(market_data.history, t["ticker"])
        f_b = ex.submit(market_data.history, market_data.BENCHMARK)
        f_f = ex.submit(research.fundamentals, t["ticker"])
        f_n = ex.submit(research.news, t["ticker"])
        f_s = ex.submit(_solana_detail, t) if net == "solana" else None
        h, bench, f, items = f_h.result(), f_b.result(), f_f.result(), f_n.result()
        sol = f_s.result() if f_s else None
    st = market_data.stats(h, bench) if h else None
    m = research.memo(t["ticker"], t["name"], st, f, items)
    out = {"token": t, "network": net, "stats": st, "fundamentals": f, "news": items,
           "flags": index_builder.forensic_flags(st) + research.fundamental_flags(f) if st else research.fundamental_flags(f),
           "memo": m, "series": [{"t": a, "close": b} for a, b in zip(h["t"], h["close"])][::3] if h else []}
    if net == "solana":
        out["solana"] = sol
    else:
        out["base_market"] = basestonk.market_for(t["ticker"], t["contract_address"], launches=basestonk.launch_counts())
    return out


@router.post("/strategy/parse")
def parse(req: ParseRequest):
    c = strategy.parse_with_ai(req.instructions, _tokens(_net(req.network or "base")))
    if req.network:
        c["network"] = _net(req.network)
    return c


@router.post("/index/build")
def build(req: BuildRequest):
    net = _net(req.network or (req.constraints or {}).get("network"))
    if req.constraints:
        c = strategy.validate({**strategy.DEFAULTS, **req.constraints, "network": net}, [])
    elif req.instructions:
        if not req.network:  # "an index of xStocks on Solana" picks the network itself
            net = strategy.parse(req.instructions, [])["network"]
        c = strategy.parse_with_ai(req.instructions, _tokens(net))
        c["network"] = net
    else:
        c = strategy.validate({**strategy.DEFAULTS, "network": net}, [])
    try:
        out = index_builder.build(c)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Market data unavailable: {clean(e)}")
    if "error" in out:
        raise HTTPException(status_code=400, detail=out["error"])
    return out


@router.post("/portfolio")
def analyze_portfolio(req: PortfolioRequest):
    net = _net(req.network or (req.target or {}).get("network"))
    where = index_builder.NETWORK_NAME[net]
    wallet = None
    holdings = dict(req.holdings or {})
    if req.address:
        try:
            wallet = solana.wallet_balances(req.address) if net == "solana" else portfolio.wallet_balances(req.address)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=clean(e))
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"{where} RPC unavailable: {clean(e)}")
        for k, v in wallet["balances"].items():
            holdings[k] = holdings.get(k, 0) + v
    known = {t["ticker"] for t in _tokens(net)}
    merged: Dict[str, float] = {}
    for k, v in holdings.items():
        if v and v > 0:
            tk = _ticker(net, k, known)
            merged[tk] = merged.get(tk, 0) + v
    if not merged and not req.cash_usd:
        return {"wallet": wallet, "empty": True, "network": net,
                "message": f"No {where} tokenized-stock balances found." if wallet else "Add holdings or connect a wallet."}
    out = portfolio.analyze(merged, req.target, req.cash_usd, req.drift_threshold_pct, net)
    out["wallet"] = wallet
    return out
