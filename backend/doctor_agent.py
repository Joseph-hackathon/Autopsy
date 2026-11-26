"""
Autopsy 3.0 — Feature 5: Evidence-Based AI Investigator.

The model only receives the deterministic engine's outputs and the evidence
graph. It must cite evidence IDs ([E3]), label interpretations, disclose
missing data, and may not change scores. Citations are checked after
generation; a report citing unknown evidence is rejected in favour of the
deterministic template report.
"""
import json
import os
import re
import time
from typing import Any, Dict, Optional, Tuple

import requests
from dotenv import load_dotenv

from agent_tools import generate_evidence_graph

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}

GUARDRAILS = (
    "You are the Autopsy Evidence Investigator. Rules you must follow:\n"
    "1. Use ONLY the evidence and engine outputs provided. Never invent metrics, dates, events or sources.\n"
    "2. Cite evidence IDs in square brackets after every factual claim, e.g. [E2]. Do not cite IDs that are not listed.\n"
    "3. Never change or recompute the Terminal Death Score, organ scores or the failure type. Report them as given.\n"
    "4. Prefix any interpretation with 'Interpretation:'. Correlation and time order are not causation.\n"
    "5. State missing or estimated data plainly. ESTIMATED and DATA_UNAVAILABLE values are not facts.\n"
    "6. The score is a severity index, not a probability of failure. This is not investment advice.\n"
    "Tone: clinical, precise, brief."
)


def investigation(symbol: str) -> Dict[str, Any]:
    key = symbol.upper()
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    ev = generate_evidence_graph(key, persist=False)
    if "error" not in ev:
        _CACHE[key] = (time.time(), ev)
    return ev


def evidence_brief(ev: Dict[str, Any]) -> str:
    g = ev.get("failure_graph") or {}
    lines = [f"ASSET: {ev['name']} ({ev['token']})",
             f"ENGINE OUTPUT (deterministic, do not alter): score {ev['score']}/100, verdict {ev['risk_level']}, "
             f"failure type {ev['diagnosis']['failure_type']}, primary {ev['diagnosis']['primary']}, "
             f"data coverage {int(ev['data_coverage'] * 100)}%, confidence {ev['confidence']}.",
             "EVIDENCE:"]
    for n in g.get("nodes", []):
        w = n.get("window") or {}
        lines.append(f"[{n['id']}] {n['category']} | {n['title']} | status={n.get('status')} | rel={n['relationship']} | "
                     f"window={w.get('label')} {w.get('start') or ''}..{w.get('end') or ''} | source={n.get('source')}"
                     + (f" | detail={n['detail']}" if n.get("detail") else ""))
    for e in g.get("edges", []):
        lines.append(f"EDGE {e['from']} -> {e['to']} ({e['relationship']}): {e['label']}")
    if g.get("missing_evidence"):
        lines.append("MISSING: " + "; ".join(f"{m['organ']} ({m['reason']})" for m in g["missing_evidence"]))
    mc = (ev.get("market_context") or {}).get("classification") or {}
    if mc.get("label"):
        lines.append(f"MARKET CONTEXT: {mc['label']} - {mc.get('explanation')}")
    return "\n".join(lines)


def _openai(messages, json_mode=False) -> Tuple[Optional[str], Optional[str]]:
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None, "OPENAI_API_KEY is not configured"
    payload = {"model": MODEL, "messages": messages, "temperature": 0.2}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    try:
        r = requests.post("https://api.openai.com/v1/chat/completions", json=payload, timeout=40,
                          headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        if r.status_code != 200:
            return None, f"OpenAI HTTP {r.status_code}"
        return r.json()["choices"][0]["message"]["content"], None
    except Exception as e:
        return None, str(e)[:160]


def _bad_citations(text: str, valid: set) -> set:
    return {c for c in re.findall(r"\[(E\d+)\]", text or "") if c not in valid}


def chat_with_doctor(message: str, token_context: Optional[str] = None) -> Dict[str, Any]:
    if not token_context:
        return {"reply": "Run an investigation first; I only answer from collected evidence.", "mode": "none"}
    ev = investigation(token_context)
    if "error" in ev:
        return {"reply": f"No evidence available: {ev['error']}", "mode": "none"}
    valid = {n["id"] for n in ev["failure_graph"]["nodes"]}
    text, err = _openai([{"role": "system", "content": GUARDRAILS + "\n\n" + evidence_brief(ev)},
                         {"role": "user", "content": message}])
    if text and not _bad_citations(text, valid):
        return {"reply": text, "mode": "ai", "model": MODEL}
    reason = err or "AI answer cited evidence that does not exist and was discarded"
    return {"reply": _deterministic_answer(ev, message), "mode": "deterministic", "note": reason}


def _deterministic_answer(ev: Dict[str, Any], message: str) -> str:
    """Rule-based answer, chosen by what the question asks, citing evidence IDs."""
    q = (message or "").lower()
    low = lambda x: (x or "").lower()
    d = ev["diagnosis"]
    nodes = [n for n in ev["failure_graph"]["nodes"] if n["category"] != "Assessment"]
    miss = ev["failure_graph"].get("missing_evidence") or []
    cite = lambda ns: "\n".join(f"• {n['title']} [{n['id']}] ({n['relationship']}, {n.get('source')})" for n in ns)
    head = f"{ev['name']} scores {ev['score']}/100 ({low(ev['risk_level'])})."
    if any(w in q for w in ("missing", "not measured", "unknown", "gap", "coverage")):
        if not miss:
            return f"{head} Every vital sign had real data this time ({int(ev['data_coverage'] * 100)}% coverage)."
        return (f"{head} {len(miss)} of 8 vital signs had no real data and were left out of the score:\n"
                + "\n".join(f"• {m['organ']}: {m['reason']}" for m in miss))
    if any(w in q for w in ("market", "project-specific", "sector", "benchmark", "contagion")):
        c = (ev.get("market_context") or {}).get("classification") or {}
        if c.get("label") and c["label"] != "UNDETERMINED":
            ref = [n for n in nodes if n["category"] == "Market Context"]
            return f"{low(c['label']).capitalize()}. {c.get('explanation')}" + (f"\n{cite(ref)}" if ref else "")
        return f"{head} Market context could not be assessed: {(ev.get('market_context') or {}).get('reason') or 'CoinMarketCap market data was unavailable'}."
    if any(w in q for w in ("watch", "next", "monitor", "future")):
        lq = (ev.get("liquidity") or {})
        cur = lq.get("current") or {}
        tips = []
        if cur.get("liquidity_usd") is not None:
            tips.append(f"DEX liquidity, now ${cur['liquidity_usd']:,.0f} ({cur.get('liquidity_to_mcap_pct')}% of market cap); the largest pool holds {cur.get('top_pool_share_pct')}%.")
        tips.append(f"Trading volume, now ${ev['raw_metrics'].get('volume_24h', 0):,.0f} a day.")
        if (lq.get("drain") or {}).get("status") != "HISTORICAL_DATA":
            tips.append("Add it to your watchlist so Autopsy stores daily snapshots; trends need at least three over 12 hours.")
        return f"{head} Worth watching:\n" + "\n".join(f"• {t}" for t in tips)
    lead = sorted(nodes, key=lambda n: n["relationship"] != "confirmed")[:4]
    kind = "No structural failure type applies" if d["failure_type"] == "NOT APPLICABLE" else f"Failure type: {low(d['failure_type'])}"
    return f"{head} {kind} (primary signal: {low(d['primary'])}). The main evidence:\n{cite(lead) or 'No deterioration signals were found.'}"


def generate_report(symbol: str) -> Dict[str, Any]:
    ev = investigation(symbol)
    if "error" in ev:
        return {"error": ev["error"]}
    valid = {n["id"] for n in ev["failure_graph"]["nodes"]}
    schema = ('Return JSON: {"executive_summary": str, "market_context": str, "liquidity": str, '
              '"evidence_chain": [{"evidence": "E#", "finding": str, "relationship": "observed|correlated|inferred|confirmed"}], '
              '"failure_taxonomy": str, "interpretations": [str], "limitations": [str]}. '
              "Every factual sentence cites [E#]. Interpretations go only in 'interpretations'.")
    text, err = _openai([{"role": "system", "content": GUARDRAILS + "\n\n" + evidence_brief(ev)},
                         {"role": "user", "content": f"Write the forensic report for {ev['token']}. {schema}"}], json_mode=True)
    report, mode = None, "deterministic"
    if text:
        try:
            cand = json.loads(text)
            bad = _bad_citations(json.dumps(cand), valid) | {c.get("evidence") for c in cand.get("evidence_chain", [])
                                                             if c.get("evidence") not in valid}
            if not bad:
                report, mode = cand, "ai"
            else:
                err = f"AI report cited unknown evidence {sorted(x for x in bad if x)}; replaced with deterministic report"
        except ValueError:
            err = "AI returned invalid JSON; replaced with deterministic report"
    if report is None:
        report = _template_report(ev)
    return {"symbol": ev["token"], "mode": mode, "model": MODEL if mode == "ai" else None, "note": err,
            "report": report, "score": ev["score"], "verdict": ev["risk_level"], "diagnosis": ev["diagnosis"],
            "data_coverage": ev["data_coverage"], "evidence": ev["failure_graph"]["nodes"],
            "generated_at": ev["investigated_at"]}


def _template_report(ev: Dict[str, Any]) -> Dict[str, Any]:
    d = ev["diagnosis"]
    nodes = ev["failure_graph"]["nodes"]
    by_cat = lambda c: [n for n in nodes if n["category"] == c]
    cite = lambda ns: " ".join(f"[{n['id']}]" for n in ns)
    mc = (ev.get("market_context") or {}).get("classification") or {}
    lc = (ev.get("liquidity") or {}).get("current") or {}
    return {
        "executive_summary": _summary_sentence(ev, d, nodes) + f" {cite(by_cat('Assessment'))}",
        "market_context": (f"{mc['label']}: {mc.get('explanation')} {cite(by_cat('Market Context'))}" if mc.get("label")
                           else "Market context unavailable (CoinMarketCap Pro endpoints not reachable)."),
        "liquidity": (f"Observed DEX liquidity ${lc.get('liquidity_usd', 0):,.0f} across {lc.get('pool_count')} pool(s), "
                      f"{lc.get('liquidity_to_mcap_pct')}% of market cap. {cite(by_cat('Liquidity'))}" if lc else "No DEX pool data."),
        "evidence_chain": [{"evidence": n["id"], "finding": n["title"], "relationship": n["relationship"]} for n in nodes],
        "failure_taxonomy": f"{d['failure_type']} — {d['primary']}" + (f" / {d['secondary']}" if d.get("secondary") else ""),
        "interpretations": [],
        "limitations": [f"{m['organ']}: {m['reason']}" for m in ev["failure_graph"].get("missing_evidence", [])] +
                       ["The score is a severity index, not a calibrated probability of failure.",
                        "On-chain transaction counts in the telemetry panel are estimates and do not affect scores."],
    }


def _summary_sentence(ev: Dict[str, Any], d: Dict[str, Any], nodes) -> str:
    """Plain-English summary in sentence case, citing the strongest evidence."""
    low = lambda s: (s or "").lower()
    ftype = "no structural failure type applies" if d["failure_type"] == "NOT APPLICABLE" else f"the failure type is {low(d['failure_type'])}"
    pool = [n for n in nodes if n["category"] != "Assessment" and n["relationship"] in ("confirmed", "observed")]
    lead = sorted(pool, key=lambda n: n["relationship"] != "confirmed")[:3]
    soft = lambda t: t[0].lower() + t[1:] if len(t) > 1 and t[1].islower() else t
    found = "; ".join(f"{soft(n['title'])} [{n['id']}]" for n in lead)
    return (f"{ev['name']} scores {ev['score']}/100 and is assessed as {low(ev['risk_level'])}; {ftype} "
            f"(primary signal: {low(d['primary'])}). This rests on {int(ev['data_coverage'] * 100)}% of the planned evidence"
            + (f", led by: {found}." if found else "."))
