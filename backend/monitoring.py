"""
Autopsy 3.0 — Feature 4: Continuous Project Monitoring.

Scheduled snapshots (not streaming). Each run re-collects market and DEX data
for every watched asset, compares it with the previous stored snapshot, and
records an event when a configured threshold is crossed. Every event names the
metric, the comparison baseline time, the source and the collection time.
"""
from typing import Any, Dict, List

import storage
from agent_tools import generate_evidence_graph
from forensic_telemetry import shutdown_record

DEFAULT_THRESHOLDS = {"liquidity_drop_pct": 20.0, "volume_drop_pct": 50.0, "price_drop_pct": 15.0}


def _pct(prev, cur):
    if prev in (None, 0) or cur is None:
        return None
    return 100.0 * (cur - prev) / prev


def check_asset(symbol: str, cmc_id: int, owners: List[Dict[str, Any]]) -> Dict[str, Any]:
    prev_market = storage.market_history(cmc_id, days=30)
    prev_liq = storage.liquidity_history(cmc_id, days=30)
    prev_m = prev_market[-1] if prev_market else None
    prev_l = prev_liq[-1] if prev_liq else None

    result = generate_evidence_graph(symbol, persist=True)
    if "error" in result:
        return {"symbol": symbol, "error": result["error"]}

    cur_m = result["raw_metrics"]
    cur_l = (result.get("liquidity") or {}).get("current") or {}
    checks = []
    if prev_m:
        checks.append(("price", "price_drop_pct", prev_m.get("price"), cur_m.get("price"), prev_m["collected_at"], result.get("quote_source")))
        checks.append(("volume_24h", "volume_drop_pct", prev_m.get("volume_24h"), cur_m.get("volume_24h"), prev_m["collected_at"], result.get("quote_source")))
    if prev_l and cur_l.get("liquidity_usd") is not None:
        checks.append(("dex_liquidity", "liquidity_drop_pct", prev_l.get("liquidity_usd"), cur_l.get("liquidity_usd"), prev_l["t"],
                       (result.get("liquidity") or {}).get("source")))

    fired = []
    for owner in owners:
        for metric, tkey, prev, cur, base_at, source in checks:
            chg = _pct(prev, cur)
            thr = owner.get(tkey) or DEFAULT_THRESHOLDS[tkey]
            if chg is not None and chg <= -thr:
                ev = dict(owner=owner["owner"], symbol=symbol, cmc_id=cmc_id, kind=f"{metric}_drop",
                          severity="HIGH" if chg <= -2 * thr else "MEDIUM", metric=metric, previous=prev, current=cur,
                          change_pct=round(chg, 2), source=source,
                          message=f"{symbol} {metric.replace('_', ' ')} fell {abs(chg):.1f}% vs snapshot of {base_at} (threshold {thr:g}%).")
                storage.add_event(**ev, baseline_at=storage._aware(_parse(base_at)))
                fired.append(ev)
        rec = shutdown_record(symbol)
        if rec and not any(e["kind"] == "official_shutdown" for e in storage.events(owner["owner"], 200) if e["cmc_id"] == cmc_id):
            ev = dict(owner=owner["owner"], symbol=symbol, cmc_id=cmc_id, kind="official_shutdown", severity="HIGH",
                      metric="official_shutdown", message=f"{symbol}: {rec['summary']} ({rec['url']})", source=rec["platform"])
            storage.add_event(**ev)
            fired.append(ev)
    return {"symbol": symbol, "events": len(fired), "score": result["score"], "verdict": result["risk_level"]}


def _parse(ts: str):
    from datetime import datetime, timezone
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def run(owner: str = None) -> Dict[str, Any]:
    watched = storage.watchlist(owner) if owner else storage.all_watched()
    by_asset: Dict[int, Dict[str, Any]] = {}
    for w in watched:
        a = by_asset.setdefault(w["cmc_id"], {"symbol": w["symbol"], "owners": []})
        a["owners"].append(w)
    results = [check_asset(a["symbol"], cid, a["owners"]) for cid, a in by_asset.items()]
    return {"assets_checked": len(results), "results": results, "collected_at": storage.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}
