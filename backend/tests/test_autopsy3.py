"""Offline tests for the Autopsy 3.0 analytics. Fixtures mirror CoinMarketCap Pro response shapes."""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

import cmc_pro  # noqa: E402
import liquidity  # noqa: E402
import market_context  # noqa: E402
import score_engine  # noqa: E402


def _asset(i, sym, p7, p30, p90, tags=()):
    return {"id": i, "symbol": sym, "tags": list(tags),
            "quote": {"USD": {"percent_change_7d": p7, "percent_change_30d": p30, "percent_change_90d": p90,
                              "percent_change_1h": 0.1, "percent_change_24h": -1, "percent_change_60d": p90 / 2}}}


LISTINGS = [_asset(1, "BTC", -5, -10, -15), _asset(1027, "ETH", -6, -12, -20)] + \
           [_asset(100 + i, f"A{i}", -4, -8, -12, ["layer-1"]) for i in range(20)] + \
           [_asset(200 + i, f"L{i}", -15, -40, -60, ["layer-2"]) for i in range(5)]
GLOBAL = {"btc_dominance": 55.1, "eth_dominance": 12.0,
          "quote": {"USD": {"total_market_cap": 3.1e12, "total_volume_24h": 9e10,
                            "total_market_cap_yesterday_percentage_change": -1.2}}}


def fake_get(path, params, trace, new_in_3, ttl=0):
    if path.endswith("global-metrics/quotes/latest"):
        return GLOBAL, None
    if path.endswith("listings/latest"):
        return LISTINGS, None
    if path.endswith("quotes/latest"):
        ids = [int(x) for x in params["id"].split(",")]
        table = {a["id"]: a for a in LISTINGS}
        table[999] = _asset(999, "DEAD", -30, -70, -90, ["layer-2"])
        return {str(i): [table[i]] for i in ids if i in table}, None
    return None, "not on plan"


def setup_module(_):
    cmc_pro._get = fake_get


def test_project_specific_classification():
    out = market_context.analyze({"id": 999, "symbol": "DEAD"}, {}, None)
    c = out["classification"]
    assert out["status"] == "LIVE_DATA"
    assert c["label"] == "PROJECT-SPECIFIC DETERIORATION"
    assert c["excess_vs_market"] < -15
    assert out["sector"]["tag"] == "layer-2"
    assert out["correlation"]["type"] == "return_profile_similarity"  # OHLCV not on plan


def test_market_wide_classification():
    global LISTINGS
    saved = LISTINGS
    LISTINGS = [_asset(300 + i, f"M{i}", -15, -35, -50) for i in range(30)] + [saved[0], saved[1]]
    try:
        out = market_context.analyze({"id": 300, "symbol": "M0"}, {}, None)
        assert out["classification"]["label"] == "MARKET-WIDE STRESS"
        assert out["global"]["stress_index"]["value"] > 45
    finally:
        LISTINGS = saved


def test_no_key_is_unavailable_not_invented():
    cmc_pro._get = lambda *a, **k: (None, "CMC_API_KEY not configured")
    try:
        out = market_context.analyze({"id": 1, "symbol": "BTC"}, {"percent_change_30d": -50}, None)
        # Spec 6.4: never LIVE without a live source; the last stored snapshot is served as stale history.
        assert out["status"] in ("DATA_UNAVAILABLE", "HISTORICAL_DATA")
        if out["status"] == "HISTORICAL_DATA":
            assert out["stale_since"] and out["global"]["stale"]
            assert all(b["status"] != "LIVE_DATA" for b in out["benchmarks"])
        else:
            assert out["global"]["stress_index"]["value"] is None
    finally:
        cmc_pro._get = fake_get


def test_pearson():
    assert abs(market_context._pearson([1, 2, 3, 4], [2, 4, 6, 8]) - 1) < 1e-9
    assert market_context._pearson([1, 1, 1], [1, 2, 3]) is None


def test_drain_needs_history_then_reports_scenarios():
    now = datetime.now(timezone.utc)
    f = "%Y-%m-%dT%H:%M:%SZ"
    assert liquidity._drain([{"t": now.strftime(f), "liquidity_usd": 1e6}], now)["status"] == "INSUFFICIENT_HISTORY"
    # Liquidity falling 10% per day over 10 days
    falling = [{"t": (now - timedelta(days=d)).strftime(f), "liquidity_usd": 1e6 * (0.9 ** (10 - d))} for d in range(10, -1, -1)]
    out = liquidity._drain(falling, now)
    assert out["status"] == "HISTORICAL_DATA"
    assert abs(out["daily_change_pct"] + 10.0) < 0.01
    sc = out["scenarios"]
    assert sc["accelerated"]["days_to_half"] < sc["conservative"]["days_to_half"]
    assert abs(sc["conservative"]["days_to_half"] - 6.6) < 0.1  # ln2 / -ln(0.9)
    # Rising liquidity: no exhaustion scenario
    rising = [{"t": r["t"], "liquidity_usd": 1e12 / r["liquidity_usd"]} for r in falling]
    assert liquidity._drain(rising, now)["scenarios"] is None


def test_score_excludes_missing_organs():
    q = {"percent_change_90d": -95, "percent_change_30d": -60, "percent_change_7d": -20, "market_cap": 1e6, "volume_24h": 500}
    out = score_engine.calculate(q, {"identity_confidence": 100}, liquidity={}, security={}, contagion={},
                                 shutdown=None, defillama={}, cmc_meta={})
    assert out["organs"]["liquidity"]["score"] is None
    assert out["organs"]["holders"]["status"] == "DATA_UNAVAILABLE"
    assert out["data_coverage"] == 0.3  # market + trading only
    assert out["confidence"] == "LOW"
    assert out["vital_scores"]["market"] == 95


def test_shutdown_record_floors_score():
    q = {"percent_change_90d": -10, "percent_change_30d": -5, "percent_change_7d": -1, "market_cap": 1e9, "volume_24h": 1e8}
    out = score_engine.calculate(q, {}, liquidity={}, security={}, contagion={},
                                 shutdown={"url": "https://example.org", "summary": "wind-down"}, defillama={}, cmc_meta={})
    assert out["total_score"] >= 89.4
    assert out["diagnosis"]["failure_type"] == "PROTOCOL SUNSET & SHUTDOWN"


def test_market_wide_maps_to_not_applicable():
    q = {"percent_change_90d": -50, "percent_change_30d": -35, "percent_change_7d": -10, "market_cap": 1e9, "volume_24h": 5e7}
    out = score_engine.calculate(q, {}, liquidity={"current": {"liquidity_to_mcap_pct": 4.0, "pool_count": 12}},
                                 security={}, contagion={"classification": {"label": "MARKET-WIDE STRESS"}},
                                 shutdown=None, defillama={}, cmc_meta={})
    assert out["diagnosis"]["failure_type"] == "NOT APPLICABLE"
    assert out["diagnosis"]["primary"] == "MARKET-WIDE DRAWDOWN"
