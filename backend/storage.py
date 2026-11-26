"""
Timestamped observation store for Autopsy 3.0.

Uses DATABASE_URL (Postgres, e.g. Neon via the Vercel marketplace) when set,
otherwise a local SQLite file. On Vercel without DATABASE_URL the SQLite file
lives in /tmp and is wiped between cold starts; /api/health reports this.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (Column, DateTime, Float, Integer, MetaData, String, Table, Text,
                        create_engine, delete, insert, select)

_url = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
if _url:
    if _url.startswith("postgres://"):
        _url = "postgresql://" + _url[len("postgres://"):]
    if _url.startswith("postgresql://"):
        _url = "postgresql+psycopg://" + _url[len("postgresql://"):]
    STORAGE_MODE = "persistent"
else:
    _dir = "/tmp" if os.getenv("VERCEL") else os.path.dirname(os.path.abspath(__file__))
    _url = f"sqlite:///{os.path.join(_dir, 'autopsy_snapshots.db')}"
    STORAGE_MODE = "ephemeral" if os.getenv("VERCEL") else "local"

engine = create_engine(_url, pool_pre_ping=True, future=True)
meta = MetaData()

market_snapshots = Table(
    "market_snapshots", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("cmc_id", Integer, index=True), Column("symbol", String(32)),
    Column("collected_at", DateTime(timezone=True), index=True),
    Column("source", String(64)), Column("status", String(32)),
    Column("price", Float), Column("market_cap", Float), Column("volume_24h", Float),
    Column("pct_24h", Float), Column("pct_7d", Float), Column("pct_30d", Float), Column("pct_90d", Float),
)

dex_pool_snapshots = Table(
    "dex_pool_snapshots", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("cmc_id", Integer, index=True), Column("symbol", String(32)),
    Column("collected_at", DateTime(timezone=True), index=True),
    Column("source", String(64)), Column("pair_address", String(128)), Column("dex", String(64)),
    Column("network", String(64)), Column("liquidity_usd", Float), Column("volume_24h_usd", Float),
    Column("txns_24h", Integer),
)

investigations = Table(
    "investigations", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("cmc_id", Integer, index=True), Column("symbol", String(32)),
    Column("created_at", DateTime(timezone=True), index=True),
    Column("score", Float), Column("verdict", String(64)), Column("failure_type", String(64)),
    Column("summary_json", Text),
)

watchlists = Table(
    "watchlists", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("owner", String(64), index=True), Column("symbol", String(32)), Column("cmc_id", Integer),
    Column("added_at", DateTime(timezone=True)),
    Column("liquidity_drop_pct", Float, default=20.0), Column("volume_drop_pct", Float, default=50.0),
    Column("price_drop_pct", Float, default=15.0),
)

monitoring_events = Table(
    "monitoring_events", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("owner", String(64), index=True), Column("symbol", String(32)), Column("cmc_id", Integer),
    Column("created_at", DateTime(timezone=True), index=True),
    Column("kind", String(48)), Column("severity", String(16)), Column("message", Text),
    Column("metric", String(48)), Column("previous", Float), Column("current", Float),
    Column("change_pct", Float), Column("baseline_at", DateTime(timezone=True)),
    Column("source", String(64)),
)

global_snapshots = Table(
    "global_snapshots", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("collected_at", DateTime(timezone=True), index=True),
    Column("payload", Text),
)

# Spec 6.3 entities: assets, evidence_nodes, evidence_edges, project_events
assets = Table(
    "assets", meta,
    Column("cmc_id", Integer, primary_key=True), Column("symbol", String(32)), Column("name", String(128)),
    Column("slug", String(128)), Column("contract_address", String(128)), Column("platform", String(64)),
    Column("updated_at", DateTime(timezone=True)),
)

evidence_nodes = Table(
    "evidence_nodes", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("investigation_id", Integer, index=True), Column("cmc_id", Integer, index=True),
    Column("node_key", String(16)), Column("category", String(48)), Column("relationship", String(16)),
    Column("status", String(32)), Column("title", Text), Column("metric", String(64)), Column("value", Text),
    Column("source", String(128)), Column("source_url", Text),
    Column("observed_start", String(32)), Column("observed_end", String(32)), Column("collected_at", String(32)),
    Column("trace_endpoint", String(128)),
)

evidence_edges = Table(
    "evidence_edges", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("investigation_id", Integer, index=True), Column("from_key", String(16)), Column("to_key", String(16)),
    Column("relationship", String(16)), Column("label", Text),
)

project_events = Table(
    "project_events", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("cmc_id", Integer, index=True), Column("symbol", String(32)), Column("event_date", String(16)),
    Column("kind", String(48)), Column("summary", Text), Column("source", String(128)), Column("url", Text),
    Column("status", String(32)), Column("recorded_at", DateTime(timezone=True)),
)

_ready = False


def init() -> None:
    global _ready
    if not _ready:
        meta.create_all(engine)
        _ready = True


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _rows(result) -> List[Dict[str, Any]]:
    out = []
    for r in result.mappings():
        d = dict(r)
        for k, v in d.items():
            if isinstance(v, datetime):
                d[k] = _aware(v).strftime("%Y-%m-%dT%H:%M:%SZ")
        out.append(d)
    return out


def save_market_snapshot(cmc_id: int, symbol: str, quote: Dict[str, Any], source: str, status: str) -> None:
    init()
    with engine.begin() as c:
        c.execute(insert(market_snapshots).values(
            cmc_id=cmc_id, symbol=symbol, collected_at=utcnow(), source=source, status=status,
            price=quote.get("price"), market_cap=quote.get("market_cap"), volume_24h=quote.get("volume_24h"),
            pct_24h=quote.get("percent_change_24h"), pct_7d=quote.get("percent_change_7d"),
            pct_30d=quote.get("percent_change_30d"), pct_90d=quote.get("percent_change_90d")))


def save_pool_snapshots(cmc_id: int, symbol: str, pools: List[Dict[str, Any]]) -> None:
    if not pools:
        return
    init()
    ts = utcnow()
    with engine.begin() as c:
        c.execute(insert(dex_pool_snapshots), [{
            "cmc_id": cmc_id, "symbol": symbol, "collected_at": ts, "source": p.get("source"),
            "pair_address": p.get("pair_address"), "dex": p.get("dex"), "network": p.get("network"),
            "liquidity_usd": p.get("liquidity_usd"), "volume_24h_usd": p.get("volume_24h_usd"),
            "txns_24h": p.get("txns_24h")} for p in pools])


def market_history(cmc_id: int, days: int = 90) -> List[Dict[str, Any]]:
    init()
    since = utcnow() - timedelta(days=days)
    with engine.connect() as c:
        return _rows(c.execute(select(market_snapshots).where(market_snapshots.c.cmc_id == cmc_id,
                                                               market_snapshots.c.collected_at >= since)
                               .order_by(market_snapshots.c.collected_at)))


def liquidity_history(cmc_id: int, days: int = 90) -> List[Dict[str, Any]]:
    """Total observed liquidity per collection run (one point per snapshot batch)."""
    init()
    since = utcnow() - timedelta(days=days)
    with engine.connect() as c:
        rows = _rows(c.execute(select(dex_pool_snapshots).where(dex_pool_snapshots.c.cmc_id == cmc_id,
                                                                 dex_pool_snapshots.c.collected_at >= since)
                               .order_by(dex_pool_snapshots.c.collected_at)))
    batches: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        b = batches.setdefault(r["collected_at"], {"t": r["collected_at"], "liquidity_usd": 0.0,
                                                   "volume_24h_usd": 0.0, "pools": 0, "source": r["source"]})
        b["liquidity_usd"] += r["liquidity_usd"] or 0
        b["volume_24h_usd"] += r["volume_24h_usd"] or 0
        b["pools"] += 1
    return list(batches.values())


def save_investigation(cmc_id: int, symbol: str, score: float, verdict: str, failure_type: str,
                       summary: Dict[str, Any]) -> Optional[int]:
    init()
    with engine.begin() as c:
        r = c.execute(insert(investigations).values(cmc_id=cmc_id, symbol=symbol, created_at=utcnow(), score=score,
                                                    verdict=verdict, failure_type=failure_type,
                                                    summary_json=json.dumps(summary, default=str)[:20000]))
        return r.inserted_primary_key[0] if r.inserted_primary_key else None


def save_asset(identity: Dict[str, Any]) -> None:
    init()
    plat = identity.get("platform") if isinstance(identity.get("platform"), dict) else {}
    with engine.begin() as c:
        c.execute(delete(assets).where(assets.c.cmc_id == int(identity["id"])))
        c.execute(insert(assets).values(cmc_id=int(identity["id"]), symbol=identity.get("symbol"), name=identity.get("name"),
                                        slug=identity.get("slug"), contract_address=identity.get("contract_address"),
                                        platform=(plat or {}).get("name"), updated_at=utcnow()))


def save_evidence(investigation_id: Optional[int], cmc_id: int, graph: Dict[str, Any]) -> None:
    if investigation_id is None:
        return
    init()
    nodes = [{
        "investigation_id": investigation_id, "cmc_id": cmc_id, "node_key": n["id"], "category": n.get("category"),
        "relationship": n.get("relationship"), "status": n.get("status"), "title": n.get("title"), "metric": n.get("metric"),
        "value": json.dumps(n.get("value"), default=str), "source": n.get("source"), "source_url": n.get("source_url"),
        "observed_start": (n.get("window") or {}).get("start"), "observed_end": (n.get("window") or {}).get("end"),
        "collected_at": n.get("collected_at"), "trace_endpoint": (n.get("trace") or {}).get("endpoint"),
    } for n in graph.get("nodes", [])]
    edges = [{"investigation_id": investigation_id, "from_key": e["from"], "to_key": e["to"],
              "relationship": e.get("relationship"), "label": e.get("label")} for e in graph.get("edges", [])]
    with engine.begin() as c:
        if nodes:
            c.execute(insert(evidence_nodes), nodes)
        if edges:
            c.execute(insert(evidence_edges), edges)


def save_project_event(cmc_id: int, symbol: str, record: Dict[str, Any]) -> None:
    """Record a verified shutdown/deprecation once per asset."""
    init()
    with engine.begin() as c:
        exists = c.execute(select(project_events.c.id).where(project_events.c.cmc_id == cmc_id,
                                                             project_events.c.url == record.get("url"))).first()
        if not exists:
            c.execute(insert(project_events).values(cmc_id=cmc_id, symbol=symbol, event_date=record.get("date"),
                                                    kind="official_shutdown", summary=record.get("summary"),
                                                    source=record.get("platform"), url=record.get("url"),
                                                    status=record.get("status"), recorded_at=utcnow()))


def investigation_history(cmc_id: int, limit: int = 20) -> List[Dict[str, Any]]:
    init()
    with engine.connect() as c:
        rows = _rows(c.execute(select(investigations.c.created_at, investigations.c.score, investigations.c.verdict,
                                      investigations.c.failure_type)
                               .where(investigations.c.cmc_id == cmc_id)
                               .order_by(investigations.c.created_at.desc()).limit(limit)))
    return rows


def recent_investigations(limit: int = 12) -> List[Dict[str, Any]]:
    init()
    with engine.connect() as c:
        return _rows(c.execute(select(investigations.c.symbol, investigations.c.cmc_id, investigations.c.created_at,
                                      investigations.c.score, investigations.c.verdict, investigations.c.failure_type)
                               .order_by(investigations.c.created_at.desc()).limit(limit)))


# ---------------- watchlists & monitoring ----------------

def watchlist(owner: str) -> List[Dict[str, Any]]:
    init()
    with engine.connect() as c:
        return _rows(c.execute(select(watchlists).where(watchlists.c.owner == owner).order_by(watchlists.c.added_at)))


def all_watched() -> List[Dict[str, Any]]:
    init()
    with engine.connect() as c:
        return _rows(c.execute(select(watchlists)))


def add_watch(owner: str, symbol: str, cmc_id: int, thresholds: Dict[str, float]) -> None:
    init()
    with engine.begin() as c:
        c.execute(delete(watchlists).where(watchlists.c.owner == owner, watchlists.c.cmc_id == cmc_id))
        c.execute(insert(watchlists).values(owner=owner, symbol=symbol, cmc_id=cmc_id, added_at=utcnow(), **thresholds))


def remove_watch(owner: str, cmc_id: int) -> None:
    init()
    with engine.begin() as c:
        c.execute(delete(watchlists).where(watchlists.c.owner == owner, watchlists.c.cmc_id == cmc_id))


def add_event(**values: Any) -> None:
    init()
    values.setdefault("created_at", utcnow())
    with engine.begin() as c:
        c.execute(insert(monitoring_events).values(**values))


def events(owner: str, limit: int = 50) -> List[Dict[str, Any]]:
    init()
    with engine.connect() as c:
        return _rows(c.execute(select(monitoring_events).where(monitoring_events.c.owner == owner)
                               .order_by(monitoring_events.c.created_at.desc()).limit(limit)))


def counts() -> Dict[str, int]:
    init()
    from sqlalchemy import func
    with engine.connect() as c:
        return {
            "investigations": c.execute(select(func.count()).select_from(investigations)).scalar() or 0,
            "watched_assets": c.execute(select(func.count(func.distinct(watchlists.c.cmc_id)))).scalar() or 0,
            "market_snapshots": c.execute(select(func.count()).select_from(market_snapshots)).scalar() or 0,
            "pool_snapshots": c.execute(select(func.count()).select_from(dex_pool_snapshots)).scalar() or 0,
            **_value_destroyed(c),
        }


def _value_destroyed(c) -> Dict[str, Any]:
    """Market value lost over 90 days, summed over the latest stored snapshot of each investigated asset.
    Lost = current market cap x (1 / (1 + change_90d) - 1), counted only for assets that fell."""
    rows = _rows(c.execute(select(market_snapshots.c.cmc_id, market_snapshots.c.market_cap, market_snapshots.c.pct_90d,
                                  market_snapshots.c.collected_at).order_by(market_snapshots.c.collected_at.desc())))
    seen, total, n = set(), 0.0, 0
    for r in rows:
        if r["cmc_id"] in seen:
            continue
        seen.add(r["cmc_id"])
        mcap, p = r.get("market_cap") or 0, r.get("pct_90d")
        if mcap > 0 and p is not None and -99.99 < p < 0:
            total += mcap * (1 / (1 + p / 100) - 1)
            n += 1
    return {"value_destroyed_90d_usd": round(total, 2), "value_destroyed_assets": n}


def save_global_snapshot(payload: Dict[str, Any]) -> None:
    init()
    with engine.begin() as c:
        c.execute(insert(global_snapshots).values(collected_at=utcnow(), payload=json.dumps(payload, default=str)))


def last_global_snapshot() -> Optional[Dict[str, Any]]:
    init()
    with engine.connect() as c:
        row = c.execute(select(global_snapshots).order_by(global_snapshots.c.collected_at.desc()).limit(1)).mappings().first()
    if not row:
        return None
    out = json.loads(row["payload"])
    out["stale_since"] = _aware(row["collected_at"]).strftime("%Y-%m-%dT%H:%M:%SZ")
    return out


def latest_by_symbols(symbols: List[str]) -> Dict[str, Dict[str, Any]]:
    """Most recent stored investigation per symbol (real, dated results only)."""
    init()
    want = {s.upper() for s in symbols}
    out: Dict[str, Dict[str, Any]] = {}
    with engine.connect() as c:
        rows = _rows(c.execute(select(investigations.c.symbol, investigations.c.created_at, investigations.c.score,
                                      investigations.c.verdict, investigations.c.failure_type, investigations.c.summary_json)
                               .order_by(investigations.c.created_at.desc()).limit(2000)))
    for r in rows:
        s = (r["symbol"] or "").upper()
        if s in want and s not in out:
            try:
                r["coverage"] = json.loads(r.pop("summary_json") or "{}").get("coverage")
            except ValueError:
                r.pop("summary_json", None)
            out[s] = r
    return out
