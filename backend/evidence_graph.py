"""
Autopsy 3.0 — Feature 3: Failure Propagation Graph 2.0.

Builds a time-ordered, source-linked evidence graph from what the
investigation actually collected. Every node carries its observation window,
collection time, source, method and status. Every edge carries an explicit
relationship label:

  observed   measured directly from source data
  correlated two signals move together under a stated comparison
  inferred   an analytical interpretation of the evidence
  confirmed  independently verified (official announcement / on-chain record)

Sequence in time is never presented as causation.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from provenance import CURATED_RECORD, DATA_UNAVAILABLE, LIVE_DATA, ONCHAIN_VERIFIED, now_iso

WINDOW_DAYS = {"1h": 1 / 24, "24h": 1, "7d": 7, "30d": 30, "60d": 60, "90d": 90}


def _window(w: str, end: datetime) -> Dict[str, str]:
    start = end - timedelta(days=WINDOW_DAYS[w])
    f = "%Y-%m-%dT%H:%M:%SZ"
    return {"start": start.strftime(f), "end": end.strftime(f), "label": w}


class _G:
    def __init__(self) -> None:
        self.nodes: List[Dict[str, Any]] = []
        self.edges: List[Dict[str, Any]] = []

    def node(self, **n: Any) -> str:
        n.setdefault("id", f"E{len(self.nodes) + 1}")
        n.setdefault("collected_at", now_iso())
        self.nodes.append(n)
        return n["id"]

    def edge(self, a: Optional[str], b: Optional[str], rel: str, label: str) -> None:
        if a and b and a != b:
            self.edges.append({"from": a, "to": b, "relationship": rel, "label": label})


def build(*, symbol: str, quote: Dict[str, Any], quote_source: str, score: Dict[str, Any], contagion: Dict[str, Any],
          liquidity: Dict[str, Any], security: Dict[str, Any], shutdown: Optional[Dict[str, Any]],
          defillama: Dict[str, Any], quote_time: Optional[str] = None) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    g = _G()
    organs = score["organs"]
    ids: Dict[str, Optional[str]] = {}

    # Market context (global)
    cls = (contagion or {}).get("classification") or {}
    glob = (contagion or {}).get("global") or {}
    stress = glob.get("stress_index") or {}
    if stress.get("value") is not None:
        b30 = (glob.get("breadth") or {}).get("30d") or {}
        ids["market_stress"] = g.node(
            category="Market Context", title=f"Global market stress: {stress['label']}",
            metric="stress_index", value=stress["value"], unit="0-100",
            detail=f"{b30.get('share_down_pct')}% of the top-200 fell >=20% over 30d; median 30d change {b30.get('median_change_pct')}%.",
            window=_window("30d", now), source="CoinMarketCap global-metrics + listings", source_url="https://coinmarketcap.com/charts/",
            status=LIVE_DATA, relationship="observed", method=(contagion.get("method") or {}).get("stress_index"))

    # Price trajectory
    for w in ("90d", "30d", "7d"):
        v = quote.get(f"percent_change_{w}")
        if isinstance(v, (int, float)) and v <= -15:
            ids[f"price_{w}"] = g.node(
                category="Market", title=f"{symbol} price {v:+.1f}% over {w}", metric=f"percent_change_{w}", value=round(v, 2),
                unit="%", baseline=f"price {w} ago", window=_window(w, now), observed_at=quote_time,
                source=quote_source, status=LIVE_DATA, relationship="observed",
                method="Point-to-point percent change reported by CoinMarketCap.")
            break

    # Relative to market
    if cls.get("label") and cls.get("status") == LIVE_DATA and cls["label"] != "NO MATERIAL DECLINE":
        rel = "correlated" if cls["label"] in ("MARKET-WIDE STRESS", "SECTOR STRESS") else "inferred"
        ids["relative"] = g.node(
            category="Market Context", title=cls["label"].title(), metric="excess_vs_market", value=cls.get("excess_vs_market"),
            unit="pts", detail=cls.get("explanation"), window=_window(cls.get("window", "30d"), now),
            source="CoinMarketCap listings + quotes", status=LIVE_DATA, relationship=rel,
            method=(contagion.get("method") or {}).get("classification"))
        if cls["label"] in ("MARKET-WIDE STRESS", "SECTOR STRESS"):
            g.edge(ids.get("market_stress"), ids.get("relative"), "correlated", "asset decline tracks the benchmark")
        else:
            g.edge(ids.get("market_stress"), ids.get("relative"), "inferred", "decline exceeds what the market explains")

    # Liquidity
    lc = (liquidity or {}).get("current") or {}
    if lc.get("liquidity_usd") is not None:
        ch = ((liquidity.get("changes") or {}).get("liquidity_7d") or (liquidity.get("changes") or {}).get("liquidity_24h"))
        title = f"DEX liquidity ${lc['liquidity_usd']:,.0f} ({lc.get('liquidity_to_mcap_pct')}% of market cap)"
        if ch:
            title += f", {ch['change_pct']:+.1f}% since {ch['baseline_at'][:10]}"
        ids["liquidity"] = g.node(
            category="Liquidity", title=title, metric="liquidity_usd", value=lc["liquidity_usd"], unit="USD",
            baseline=ch.get("baseline") if ch else None, change_pct=ch.get("change_pct") if ch else None,
            window={"start": ch["baseline_at"], "end": now_iso(), "label": "stored snapshots"} if ch else {"start": now_iso(), "end": now_iso(), "label": "snapshot"},
            source=liquidity.get("source"), source_url=(liquidity.get("pools") or [{}])[0].get("url"),
            status=LIVE_DATA if not ch else "HISTORICAL_DATA", relationship="observed",
            method=f"Sum of {lc.get('pool_count')} pools; concentration HHI {lc.get('concentration_hhi')}.")
        inferred = liquidity.get("inferred_capital_withdrawal")
        if inferred:
            ids["capital_flight"] = g.node(
                category="Liquidity", title="Inferred capital withdrawal", detail=inferred["text"],
                metric="price_adjusted_liquidity_24h", value=(liquidity["changes"]["price_adjusted_liquidity_24h"] or {}).get("change_pct"),
                unit="%", window=_window("24h", now), source="Autopsy (derived)", status="ESTIMATED", relationship="inferred",
                method=liquidity["changes"]["price_adjusted_liquidity_24h"]["method"])
            g.edge(ids["liquidity"], ids["capital_flight"], "inferred", "price-adjusted pool value fell")

    # Trading activity
    tr = organs.get("trading") or {}
    if tr.get("score") is not None and tr["score"] >= 60:
        ids["trading"] = g.node(
            category="Trading", title=f"Thin trading: 24h volume {tr['inputs'].get('turnover_pct')}% of market cap",
            metric="turnover_pct", value=tr["inputs"].get("turnover_pct"), unit="%", window=_window("24h", now),
            source=quote_source, status=LIVE_DATA, relationship="observed", method=tr.get("rule"))
        g.edge(ids.get("liquidity"), ids.get("trading"), "correlated", "thin liquidity and thin volume observed together")

    # Holders / security (on-chain)
    if (security or {}).get("status") == ONCHAIN_VERIFIED:
        flags = [k.replace("_", " ") for k in ("honeypot", "cannot_sell_all", "owner_change_balance", "is_mintable") if security.get(k)]
        ids["security"] = g.node(
            category="Security" if flags else "Holders",
            title=(f"Contract risk flags: {', '.join(flags)}" if flags else
                   f"{security.get('holder_count'):,} holders; top-10 hold {security.get('top10_holder_pct')}%") if security.get("holder_count") or flags
            else "Contract scan: no risk flags",
            metric="holder_count", value=security.get("holder_count"), window={"start": now_iso(), "end": now_iso(), "label": "scan"},
            source="GoPlus Security", source_url=security.get("url"), status=ONCHAIN_VERIFIED, relationship="observed",
            method="Contract and holder scan at collection time.")

    # TVL (DefiLlama)
    if (defillama or {}).get("available") and (defillama.get("tvl_exhaustion_rate") or 0) > 0.4:
        ids["tvl"] = g.node(
            category="Economics", title=f"TVL down {defillama.get('tvl_exhaustion_pct')} from peak",
            metric="tvl_decline_from_peak", value=defillama.get("tvl_exhaustion_rate"), unit="ratio",
            baseline=defillama.get("peak_tvl_usd"), window={"start": None, "end": now_iso(), "label": "since peak"},
            source="DefiLlama", source_url=defillama.get("llama_url"), status=LIVE_DATA, relationship="observed",
            method=f"(peak - current) / peak over {defillama.get('datapoints_tracked')} datapoints.")
        g.edge(ids.get("tvl"), ids.get("liquidity"), "correlated", "TVL and DEX liquidity both contracted")

    # Official shutdown (confirmed)
    if shutdown:
        ids["shutdown"] = g.node(
            category="Operational", title=f"Official notice: {shutdown.get('summary')}", metric="official_shutdown", value=True,
            window={"start": shutdown.get("date"), "end": shutdown.get("date"), "label": "announcement"},
            source=shutdown.get("platform"), source_url=shutdown.get("url"), status=CURATED_RECORD, relationship="confirmed",
            method="Curated, source-linked record. Verify at the URL.")
        for k in ("liquidity", "trading", "price_90d", "price_30d", "price_7d"):
            g.edge(ids.get("shutdown"), ids.get(k), "confirmed", "announced shutdown precedes/accompanies this signal")

    # Assessment (inferred)
    d = score["diagnosis"]
    ids["assessment"] = g.node(
        category="Assessment", title=f"{d['failure_type']}: {d['primary']}", metric="terminal_death_score", value=score["total_score"],
        unit="0-100", detail=f"Verdict {d['verdict']} at {int(score['data_coverage'] * 100)}% data coverage ({d['confidence']} confidence).",
        window={"start": now_iso(), "end": now_iso(), "label": "assessment"}, source="Autopsy deterministic engine",
        status=LIVE_DATA, relationship="inferred", method=score["method"]["total"])
    for k, nid in ids.items():
        if k != "assessment":
            g.edge(nid, ids["assessment"], "inferred", "evidence weighed in the assessment")

    # Chronological order: earliest window start first; undated last before assessment.
    def key(n):
        s = (n.get("window") or {}).get("start")
        return (n["category"] == "Assessment", s is None, s or "")
    g.nodes.sort(key=key)

    missing = [{"organ": k, "reason": (v.get("inputs") or {}).get("reason") or v.get("rule")}
               for k, v in organs.items() if v["score"] is None]

    return {
        "nodes": g.nodes, "edges": g.edges, "missing_evidence": missing,
        "relationship_types": {"observed": "Measured directly from source data",
                               "correlated": "Moves together under a stated comparison; not causation",
                               "inferred": "Analytical interpretation of the evidence",
                               "confirmed": "Independently verified by an official or on-chain source"},
        "generated_at": now_iso(),
    }


def legacy_timeline(graph: Dict[str, Any]) -> List[Dict[str, str]]:
    """2.0-compatible timeline rows, now labelled with real observation windows."""
    rows = []
    for n in graph["nodes"]:
        w = n.get("window") or {}
        rows.append({"day": w.get("label") or "now", "status": f"{n['category']} · {n['relationship'].upper()}",
                     "event": n["title"]})
    return rows or [{"day": "now", "status": "Stable", "event": "No deterioration signals in the collected evidence."}]
