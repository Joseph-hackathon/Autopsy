import os
import re
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import agent_tools
import cases
import cmc_pro
import doctor_agent
import market_context
import monitoring
import storage
from cmc_api import CMCClient
from provenance import ApiTrace

app = FastAPI(title="Autopsy API", version="3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Public, read-only data is cached at the CDN for two minutes and then served stale while it refreshes, so a visitor
# never waits on a cold function or a slow upstream source. Per-user routes (watchlists, monitors, POSTs) are never cached.
CACHEABLE = ("/api/stocks/universe", "/api/stocks/market", "/api/stocks/quote", "/api/stocks/chart", "/api/stocks/research",
             "/api/overview", "/api/cases")


@app.middleware("http")
async def edge_cache_and_headers(request, call_next):
    response = await call_next(request)
    if request.method == "GET" and response.status_code == 200 and request.url.path.startswith(CACHEABLE):
        response.headers["Cache-Control"] = "public, max-age=0, s-maxage=120, stale-while-revalidate=900"
    elif "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


OWNER_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _owner(owner: str) -> str:
    if not OWNER_RE.match(owner or ""):
        raise HTTPException(status_code=400, detail="Invalid watchlist owner id.")
    return owner


class InvestigateRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=40)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    token_context: Optional[str] = None


class ReportRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=40)


class WatchRequest(BaseModel):
    owner: str
    symbol: str = Field(..., min_length=1, max_length=40)
    liquidity_drop_pct: float = Field(20.0, gt=0, le=100)
    volume_drop_pct: float = Field(50.0, gt=0, le=100)
    price_drop_pct: float = Field(15.0, gt=0, le=100)


@app.get("/")
def read_root():
    return {"message": "Autopsy API is running", "version": "3.0"}


@app.get("/api/health")
def health():
    """Reports which upstream keys are configured (never their values) and the storage mode."""
    try:
        counts = storage.counts()
        storage_ok = True
    except Exception as e:
        counts, storage_ok = {"error": clean(e)}, False
    return {
        "status": "ok",
        "version": "3.0",
        "keys": {
            "CMC_API_KEY": bool(os.getenv("CMC_API_KEY")),
            "OPENAI_API_KEY": bool(os.getenv("OPENAI_API_KEY")),
            "DATABASE_URL": bool(os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")),
            "CRON_SECRET": bool(os.getenv("CRON_SECRET")),
        },
        "storage": {"mode": storage.STORAGE_MODE, "ok": storage_ok, "counts": counts},
    }


@app.post("/api/investigate")
def investigate_token(req: InvestigateRequest):
    evidence = agent_tools.generate_evidence_graph(req.symbol.strip().upper())
    if "error" in evidence:
        raise HTTPException(status_code=400, detail=evidence["error"])
    return {"status": "success", "data": evidence}


@app.post("/api/chat")
def chat(req: ChatRequest):
    return doctor_agent.chat_with_doctor(req.message, req.token_context)


@app.post("/api/report")
def report(req: ReportRequest):
    out = doctor_agent.generate_report(req.symbol.strip().upper())
    if "error" in out:
        raise HTTPException(status_code=400, detail=out["error"])
    return out


@app.get("/api/overview")
def overview():
    """Landing-page data: global market context, Autopsy's own activity, recent investigations."""
    trace = ApiTrace()
    snap = market_context.global_snapshot(trace)
    snap.pop("_listings", None)
    try:
        counts, recent = storage.counts(), storage.recent_investigations(12)
    except Exception:
        counts, recent = {}, []
    return {"market": snap, "counts": counts, "recent_investigations": recent,
            "cmc_key_configured": cmc_pro.key_configured(), "api_trace": trace.to_list()}


# ---------------- Case library ----------------

@app.get("/api/cases")
def case_library():
    return cases.library()


@app.post("/api/cases/refresh")
def case_refresh():
    """Re-investigate the case library. Throttled to once every 6 hours for public callers."""
    return cases.refresh(force=False)


# ---------------- Monitoring ----------------

@app.get("/api/watchlist")
def get_watchlist(owner: str = Query(...)):
    return {"owner": owner, "items": storage.watchlist(_owner(owner))}


@app.post("/api/watchlist")
def add_watch(req: WatchRequest):
    _owner(req.owner)
    if len(storage.watchlist(req.owner)) >= 20:
        raise HTTPException(status_code=400, detail="Watchlists are limited to 20 assets.")
    ident = CMCClient.resolve_token_identity(req.symbol.strip().upper())
    if "error" in ident:
        raise HTTPException(status_code=400, detail=ident["error"])
    storage.add_watch(req.owner, ident["symbol"], int(ident["id"]),
                      {"liquidity_drop_pct": req.liquidity_drop_pct, "volume_drop_pct": req.volume_drop_pct,
                       "price_drop_pct": req.price_drop_pct})
    return {"ok": True, "items": storage.watchlist(req.owner)}


@app.delete("/api/watchlist")
def remove_watch(owner: str = Query(...), cmc_id: int = Query(...)):
    storage.remove_watch(_owner(owner), cmc_id)
    return {"ok": True, "items": storage.watchlist(owner)}


@app.get("/api/monitor/events")
def monitor_events(owner: str = Query(...)):
    return {"owner": owner, "events": storage.events(_owner(owner))}


@app.post("/api/monitor/run")
def monitor_run_owner(owner: str = Query(...)):
    """Collect a fresh snapshot for one owner's watchlist now."""
    return monitoring.run(_owner(owner))


@app.get("/api/monitor/cron")
def monitor_cron(authorization: Optional[str] = Header(None)):
    """Scheduled run over every watched asset (Vercel Cron calls this with `Authorization: Bearer $CRON_SECRET`)."""
    secret = os.getenv("CRON_SECRET")
    if not secret or authorization != f"Bearer {secret}":
        raise HTTPException(status_code=401, detail="Unauthorized")
    out = monitoring.run()
    out["case_library"] = cases.refresh(force=True)
    return out


# ---------------- Stock Autopsy (Base) ----------------
from stocks.api import router as stocks_router  # noqa: E402
from stocks.redact import clean  # noqa: E402

app.include_router(stocks_router)
