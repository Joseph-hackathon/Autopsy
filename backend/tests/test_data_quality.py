"""Tests for source-conflict disclosure, trace linking and evidence storage."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

import data_quality  # noqa: E402
import storage  # noqa: E402

POOLS = {"pools": [
    {"pair": "X/WETH", "dex": "uniswap", "price_usd": 1.12, "liquidity_usd": 50_000, "source": "DexScreener", "url": "https://x"},
    {"pair": "X/USDC", "dex": "tiny", "price_usd": 9.99, "liquidity_usd": 500, "source": "DexScreener"},  # too thin: ignored
]}


def test_conflict_flagged_and_both_values_kept():
    out = data_quality.source_conflicts({"price": 1.00}, "CMC Pro quotes", POOLS)
    assert len(out) == 1
    c = out[0]
    assert c["diff_pct"] == 12.0
    assert [v["value"] for v in c["values"]] == [1.00, 1.12]


def test_no_conflict_within_tolerance_or_thin_pools():
    assert data_quality.source_conflicts({"price": 1.10}, "CMC", POOLS) == []
    assert data_quality.source_conflicts({"price": 1.0}, "CMC", {"pools": [POOLS["pools"][1]]}) == []


def test_trace_links_nodes_to_calls():
    trace = [
        {"provider": "CoinMarketCap", "endpoint": "/v1/cryptocurrency/map", "ok": True, "http_status": 200, "at": "t0"},
        {"provider": "CoinMarketCap", "endpoint": "/v2/cryptocurrency/quotes/latest", "ok": True, "http_status": 200, "at": "t1"},
        {"provider": "DexScreener", "endpoint": "/latest/dex/tokens/{address}", "ok": True, "http_status": 200, "at": "t2"},
    ]
    nodes = [{"source": "CMC Pro /v2/cryptocurrency/quotes/latest"}, {"source": "DexScreener"}, {"source": "Autopsy deterministic engine"}]
    data_quality.link_trace(nodes, trace)
    assert nodes[0]["trace"]["endpoint"] == "/v2/cryptocurrency/quotes/latest"
    assert nodes[1]["trace"]["provider"] == "DexScreener"
    assert "trace" not in nodes[2]


def test_evidence_and_events_are_stored():
    inv = storage.save_investigation(1, "TST", 50.0, "UNDER STRESS", "NOT APPLICABLE", {})
    assert inv
    storage.save_asset({"id": 1, "symbol": "TST", "name": "Test", "platform": {"name": "Ethereum"}})
    graph = {"nodes": [{"id": "E1", "category": "Market", "relationship": "observed", "title": "t", "window": {"start": "a"},
                        "trace": {"endpoint": "/v2/q"}}],
             "edges": [{"from": "E1", "to": "E2", "relationship": "inferred", "label": "x"}]}
    storage.save_evidence(inv, 1, graph)
    rec = {"url": "https://x.com/a", "summary": "wind-down", "platform": "X", "date": "2026-01-01", "status": "CURATED_RECORD"}
    storage.save_project_event(1, "TST", rec)
    storage.save_project_event(1, "TST", rec)  # idempotent
    from sqlalchemy import func, select
    with storage.engine.connect() as c:
        assert c.execute(select(func.count()).select_from(storage.evidence_nodes)).scalar() == 1
        assert c.execute(select(func.count()).select_from(storage.evidence_edges)).scalar() == 1
        assert c.execute(select(func.count()).select_from(storage.project_events)).scalar() == 1
        assert c.execute(select(func.count()).select_from(storage.assets)).scalar() == 1
