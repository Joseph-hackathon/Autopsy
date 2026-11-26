"""
Case library: the team's curated Autopsy 2.0 case notes, paired with the latest
real investigation Autopsy has stored for each asset.

The team's notes are shown as written (labelled as team notes). Scores, verdicts
and dates come only from stored investigations; nothing is typed in by hand.
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

import storage

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "case_library.json")
CASES: List[Dict[str, Any]] = json.load(open(_PATH))
_last_refresh = {"at": 0.0}
REFRESH_COOLDOWN_S = 6 * 3600


# Case symbol -> ticker CoinMarketCap resolves it to (stored investigations use the resolved ticker).
ALIASES = {"LUNA": "LUNC"}


def library() -> Dict[str, Any]:
    keys = {c["symbol"]: ALIASES.get(c["symbol"].upper(), c["symbol"].upper()) for c in CASES}
    latest = storage.latest_by_symbols(list(keys.values()))
    items = [{**c, "latest": latest.get(keys[c["symbol"]])} for c in CASES]
    return {"cases": items, "investigated": sum(1 for i in items if i["latest"]),
            "last_refresh": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_last_refresh["at"])) if _last_refresh["at"] else None}


def refresh(force: bool = False) -> Dict[str, Any]:
    """Re-investigate every case (persisted). Throttled unless forced by the scheduler."""
    if not force and time.time() - _last_refresh["at"] < REFRESH_COOLDOWN_S:
        return {"skipped": True, "reason": "Refreshed recently", "next_allowed_in_s": int(REFRESH_COOLDOWN_S - (time.time() - _last_refresh["at"]))}
    _last_refresh["at"] = time.time()
    from agent_tools import generate_evidence_graph

    def run(sym):
        r = generate_evidence_graph(sym, persist=True)
        return {"symbol": sym, "ok": "error" not in r, "score": r.get("score"), "error": r.get("error")}

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(run, [c["symbol"] for c in CASES]))
    return {"refreshed": sum(r["ok"] for r in results), "failed": [r for r in results if not r["ok"]]}
