"""
Autopsy 3.0 forensic orchestrator.

Pipeline (spec §5 F5 workflow):
  1. Resolve identity (CMC map)                             existing integration
  2. Market telemetry (CMC quotes, + benchmarks)            existing + new use
  3. Global market context (CMC global metrics, listings)   NEW in 3.0
  4. DEX liquidity + snapshots (CMC DEX v4 / DexScreener)   NEW in 3.0
  5. Contract security + holders (GoPlus)                   NEW in 3.0
  6. TVL (DefiLlama), curated official records              existing
  7. Deterministic scoring (provenance-aware)               reworked in 3.0
  8. Failure Propagation Graph 2.0                          NEW in 3.0
Every upstream call is recorded in `api_trace`.
"""
import traceback
from typing import Any, Dict

import cmc_pro
import data_quality
import evidence_graph
import liquidity as liquidity_mod
import market_context
import score_engine
import security_provider
import storage
from aif_framework import (AIFCounterfactualEngine, AIFNetworkDependencyEngine, AIFStateTransitionEngine,
                           AIFStatisticalEngine, AIFSurvivalKnowledgeEngine)
from cmc_api import CMCClient
from external_data_providers import ExternalForensicProviders
from forensic_telemetry import ForensicTelemetryCollector, shutdown_record
from provenance import DATA_UNAVAILABLE, LIVE_DATA, ApiTrace, now_iso

REL_TO_CONFIDENCE = {"observed": "Observed", "correlated": "Correlated", "inferred": "Inferred", "confirmed": "Confirmed"}


def _coin(v):
    """One coin object from a CMC quotes entry, whichever shape it arrives in:
    /v2 by id gives {"<id>": {...}}, by symbol gives {"<SYM>": [{...}]}."""
    if isinstance(v, list):
        v = v[0] if v else {}
    if isinstance(v, dict) and "quote" not in v and len(v) == 1:
        return _coin(next(iter(v.values())))
    return v if isinstance(v, dict) else {}


def _first(d):
    if isinstance(d, dict):
        d = list(d.values())[0] if d else {}
    if isinstance(d, list):
        d = d[0] if d else {}
    return d or {}


def generate_evidence_graph(symbol: str, persist: bool = True) -> Dict[str, Any]:
    trace = ApiTrace()
    try:
        # 1. Identity
        identity = CMCClient.resolve_token_identity(symbol)
        trace.record("CoinMarketCap", "/v1/cryptocurrency/map", params={"symbol": symbol.upper()}, ok="error" not in identity)
        if "error" in identity:
            return {"error": identity["error"]}
        cmc_id = int(identity["id"])

        # 2. Quotes: Pro (with aux metadata) first, then the 2.0 client (Pro or public asset page)
        pro_q, pro_err = cmc_pro.quotes([cmc_id], trace)
        cmc_meta: Dict[str, Any] = {}
        item = _coin(pro_q.get(str(cmc_id))) if isinstance(pro_q, dict) else {}
        pro_quote = (item.get("quote") or {}).get("USD") or {}
        if pro_quote.get("price") is None and pro_q is not None and not pro_err:
            pro_err = "Pro quote had no price for this asset"
        if pro_quote.get("price") is not None:
            quote = pro_quote
            quote_source = "CMC Pro /v2/cryptocurrency/quotes/latest"
            cmc_meta = {"num_market_pairs": item.get("num_market_pairs"), "date_added": item.get("date_added"),
                        "tags": [t.get("slug") if isinstance(t, dict) else t for t in (item.get("tags") or [])],
                        "last_updated": quote.get("last_updated")}
        else:
            latest = CMCClient.get_latest_quotes(cmc_id, slug=identity.get("slug"))
            if "error" in latest:
                return {"error": latest["error"]}
            quote = (_coin(_first(latest["data"])).get("quote") or {}).get("USD", {})
            quote_source = latest.get("_source", "CoinMarketCap")
            trace.record("CoinMarketCap", "public asset page /currencies/{slug}/", params={"slug": identity.get("slug")},
                         ok=True, error=f"Pro quotes unavailable: {pro_err}" if pro_err else None)

        # 3.0: a dead or untracked asset is still investigated. Missing live figures are reported as unavailable,
        # never as zeros: CMC's public page shows $0 price and volume for coins it no longer tracks.
        quote = dict(quote or {})
        market_note = None
        if not quote.get("price"):
            quote["price"] = None
            for k in ("volume_24h", "percent_change_1h", "percent_change_24h", "volume_change_24h"):
                if not quote.get(k):
                    quote[k] = None
            market_note = (f"CoinMarketCap does not report a live price for {identity.get('symbol', symbol)} "
                           f"(the asset is inactive or untracked). Price and 24h figures are unavailable; longer-window changes come from its last tracked data.")
            trace.record("CoinMarketCap", "live price", params={"id": cmc_id}, ok=False, error="no live price (inactive or untracked asset)")

        info_res = CMCClient.get_info(cmc_id, identity_hint=identity)
        info = _first(info_res.get("data", {}))
        trace.record("CoinMarketCap", "/v1/cryptocurrency/info", params={"id": cmc_id}, ok=bool(info.get("name")),
                     error=None if cmc_pro.key_configured() else "no key: metadata from CMC public asset page")

        mcap = quote.get("market_cap") or 0
        vol = quote.get("volume_24h") or 0

        if persist:
            try:
                storage.save_market_snapshot(cmc_id, identity["symbol"], quote, quote_source, LIVE_DATA)
            except Exception:
                pass

        # 3. Market context (Feature 1)
        contagion = market_context.analyze(identity, quote, trace)

        # 4. Liquidity (Feature 2)
        liq = liquidity_mod.analyze(identity, mcap, quote.get("percent_change_24h"), trace, persist=persist)

        # 5. Security & holders
        sec = security_provider.fetch(identity, trace)

        # 6. TVL + curated records + 2.0 telemetry (estimates are labelled)
        platform_name = identity["platform"]["name"] if isinstance(identity.get("platform"), dict) else None
        # Chain-level TVL only describes the asset when the asset IS that chain's token (e.g. SCR on Scroll,
        # or a native coin). A token merely deployed on Ethereum must not inherit Ethereum's TVL.
        is_chain_token = platform_name is None or platform_name.lower() in (identity["name"].lower(), (identity.get("slug") or "").lower())
        defillama = ExternalForensicProviders.fetch_defillama_telemetry(
            identity.get("slug") or identity["name"], (platform_name or identity["name"]) if is_chain_token else "__none__")
        trace.record("DefiLlama", "/v2/historicalChainTvl | /protocol/{slug}", params={"slug": identity.get("slug")},
                     ok=bool(defillama.get("available")), error=None if defillama.get("available") else defillama.get("message"))
        shutdown = shutdown_record(identity["symbol"]) or shutdown_record(symbol)
        legacy_dex = {"liquidity": (liq.get("current") or {}).get("liquidity_usd") or 0,
                      "active_pairs": (liq.get("current") or {}).get("pool_count") or 0}
        telemetry = ForensicTelemetryCollector.collect_telemetry(symbol=identity["symbol"], name=identity.get("name", ""),
                                                                 info_data=info, quote=quote, dex_metrics=legacy_dex, identity=identity)
        if defillama.get("available"):
            telemetry["macro_economics"].update({"tvl_peak": defillama.get("peak_tvl_usd"), "tvl_current": defillama.get("current_tvl_usd"),
                                                 "tvl_decay": defillama.get("tvl_exhaustion_rate"), "tvl_status": LIVE_DATA})

        # 7. Scoring
        score = score_engine.calculate(quote, identity, liquidity=liq, security=sec, contagion=contagion,
                                       shutdown=shutdown, defillama=defillama, cmc_meta=cmc_meta)

        # 8. Evidence graph
        graph = evidence_graph.build(symbol=identity["symbol"], quote=quote, quote_source=quote_source, score=score,
                                     contagion=contagion, liquidity=liq, security=sec, shutdown=shutdown,
                                     defillama=defillama, quote_time=cmc_meta.get("last_updated"))

        # Evidence quality (spec 7.3): disclose source conflicts as evidence, never silently pick a value
        conflicts = data_quality.source_conflicts(quote, quote_source, liq)
        if conflicts:
            nodes = graph["nodes"]
            assess = next((n for n in nodes if n["category"] == "Assessment"), None)
            for c in conflicts:
                a, b = c["values"]
                nid = f"E{len(nodes) + 1}"
                node = {"id": nid, "category": "Data Quality", "relationship": "observed", "status": LIVE_DATA,
                        "title": f"Sources disagree on price by {c['diff_pct']}%",
                        "detail": f"{a['source']}: ${a['value']:.6g} · {b['source']}: ${b['value']:.6g}. {c['note']}",
                        "metric": c["metric"], "value": c["diff_pct"], "unit": "% difference",
                        "window": {"start": now_iso(), "end": now_iso(), "label": "snapshot"},
                        "source": "CoinMarketCap vs DEX pool", "source_url": b.get("url"), "collected_at": now_iso(),
                        "method": f"|DEX - CMC| / CMC; flagged above {c['tolerance_pct']}%. Pools under $10k liquidity ignored."}
                nodes.insert(nodes.index(assess) if assess else len(nodes), node)
                if assess:
                    graph["edges"].append({"from": nid, "to": assess["id"], "relationship": "observed", "label": "data-quality caveat"})
        graph["source_conflicts"] = conflicts
        # Trace links (F3): each node points to the API call it came from
        data_quality.link_trace(graph["nodes"], trace.to_list())

        # AIF engines on measured inputs
        series = None
        corr = contagion.get("correlation") or {}
        if corr.get("type") == "daily_log_return_pearson":
            series, _ = cmc_pro.ohlcv_daily(cmc_id, 90, None)
        market_row = next((b for b in contagion.get("benchmarks", []) if b["symbol"] == "TOP-200 MEDIAN"), None) or \
            next((b for b in contagion.get("benchmarks", []) if b["symbol"] == "BTC"), None)
        dex_vol = (liq.get("current") or {}).get("volume_24h_usd")
        aif = {
            "change_points": AIFStatisticalEngine.detect_change_points(quote.get("percent_change_90d") or 0,
                                                                       quote.get("percent_change_30d") or 0,
                                                                       100 * vol / mcap if mcap else 0, series=series),
            "network_fragility": AIFNetworkDependencyEngine.evaluate_dependencies(liq, sec),
            "state_transition": AIFStateTransitionEngine.compute_state_and_divergence(score["vital_scores"], vol, dex_vol),
            "counterfactual": AIFCounterfactualEngine.decompose_failure_origin(
                quote.get("percent_change_90d") or 0, quote.get("percent_change_30d") or 0, bool(shutdown),
                benchmark_90d=market_row.get("90d") if market_row else None,
                benchmark_label=f"{market_row['symbol']} 90d change" if market_row else "market benchmark"),
            "survival_intelligence": AIFSurvivalKnowledgeEngine.match_historical_case_and_extract_lessons(
                symbol=identity["symbol"], pct_90d=quote.get("percent_change_90d") or 0, tx_decay=None,
                dev_score=score["vital_scores"].get("development") or 0, failure_type=score["diagnosis"]["failure_type"]),
        }

        causes = [{
            "title": n["title"], "evidence": n.get("detail") or n.get("method") or "",
            "source": n.get("source"), "source_url": n.get("source_url"),
            "confidence": REL_TO_CONFIDENCE.get(n["relationship"], "Inferred"), "status": n.get("status"),
            "node_id": n["id"], "data_viz": {"type": "none"},
        } for n in graph["nodes"] if n["category"] != "Assessment"]
        if not causes:
            causes.append({"title": "No deterioration signals", "evidence": "The collected evidence shows no structural deterioration.",
                           "source": "Autopsy engine", "source_url": None, "confidence": "Observed", "data_viz": {"type": "none"}})

        urls = info.get("urls", {}) or {}
        pick = lambda k: (urls.get(k) or [""])[0] if urls.get(k) else ""
        explorer = (telemetry.get("onchain") or {}).get("explorer_url") or pick("explorer")
        twitter = (shutdown or {}).get("url") or pick("twitter")

        sources_status = {
            "cmc_quotes": {"status": LIVE_DATA, "source": quote_source},
            "cmc_pro_key": cmc_pro.key_configured(),
            "market_context": contagion.get("status"),
            "liquidity": liq.get("status"),
            "security": sec.get("status"),
            "defillama": LIVE_DATA if defillama.get("available") else DATA_UNAVAILABLE,
            "onchain_activity": "ESTIMATED",
            "storage": storage.STORAGE_MODE,
        }

        result = {
            "version": "3.0",
            "investigated_at": now_iso(),
            "token": identity["symbol"], "name": identity["name"],
            "category": info.get("category") or "Unknown", "logo": info.get("logo", ""), "description": info.get("description", ""),
            "links": {"website": pick("website"), "twitter": twitter, "explorer": explorer,
                      "dexscreener": next((p.get("url") for p in liq.get("pools", []) if p.get("url")), None),
                      "defillama": defillama.get("llama_url") if defillama.get("available") else None,
                      "coinmarketcap": f"https://coinmarketcap.com/currencies/{identity.get('slug')}/" if identity.get("slug") else None,
                      "dune": ExternalForensicProviders.fetch_dune_forensics(identity["symbol"], identity.get("contract_address")).get("dune_workspace_url")},
            "raw_metrics": {
                "price": quote.get("price"), "market_cap": quote.get("market_cap") or None, "volume_24h": quote.get("volume_24h"),
                "percent_change_1h": quote.get("percent_change_1h"), "percent_change_24h": quote.get("percent_change_24h"),
                "percent_change_7d": quote.get("percent_change_7d"), "percent_change_30d": quote.get("percent_change_30d"),
                "percent_change_60d": quote.get("percent_change_60d"), "percent_change_90d": quote.get("percent_change_90d"),
                "fdv": quote.get("fully_diluted_market_cap") or None,
                "turnover_ratio": round(100 * vol / mcap, 2) if (mcap and quote.get("volume_24h") is not None) else None,
            },
            "market_note": market_note,
            "quote_source": quote_source,
            "identity": identity,
            "vital_scores": score["vital_scores"], "organs": score["organs"],
            "structural_signals": score["structural_signals"], "diagnosis": score["diagnosis"],
            "score": score["total_score"], "risk_level": score["risk_level"],
            "data_coverage": score["data_coverage"], "confidence": score["confidence"], "score_method": score["method"],
            "timeline": evidence_graph.legacy_timeline(graph),
            "causes": causes,
            "failure_graph": graph,
            "market_context": contagion,
            "liquidity": liq,
            "security": sec,
            "forensic_telemetry": telemetry,
            "external_providers": {"dexscreener": {"available": liq.get("source") == "DexScreener"}, "defillama": defillama},
            "aif_framework": aif,
            "sources_status": sources_status,
            "api_trace": trace.to_list(),
        }

        if persist:
            try:
                inv_id = storage.save_investigation(cmc_id, identity["symbol"], score["total_score"], score["risk_level"],
                                                    score["diagnosis"]["failure_type"],
                                                    {"coverage": score["data_coverage"], "classification": (contagion.get("classification") or {}).get("label")})
                storage.save_asset(identity)
                storage.save_evidence(inv_id, cmc_id, graph)
                if shutdown:
                    storage.save_project_event(cmc_id, identity["symbol"], shutdown)
                result["investigation_history"] = storage.investigation_history(cmc_id)
                result["market_history"] = storage.market_history(cmc_id)[-120:]
            except Exception as e:
                result["storage_error"] = str(e)[:160]
        return result
    except Exception as e:
        traceback.print_exc()
        return {"error": f"Investigation failed: {str(e)}", "api_trace": trace.to_list()}
