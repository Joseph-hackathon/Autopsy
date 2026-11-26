"""
Contract-level security and holder data from the GoPlus Security public API
(https://docs.gopluslabs.io). Replaces the old randomly generated honeypot,
tax, mintability and holder values.
"""
import time
from typing import Any, Dict, Optional

import requests

from provenance import DATA_UNAVAILABLE, ONCHAIN_VERIFIED, ApiTrace, get_with_retry

CHAIN_IDS = {"ethereum": "1", "bnb": "56", "bsc": "56", "binance": "56", "base": "8453", "arbitrum": "42161",
             "polygon": "137", "optimism": "10", "avalanche": "43114", "blast": "81457", "scroll": "534352",
             "linea": "59144", "zksync": "324", "fantom": "250", "cronos": "25", "mantle": "5000"}


def chain_id_for(platform: Optional[Dict[str, Any]]) -> Optional[str]:
    if not isinstance(platform, dict):
        return None
    name = f"{platform.get('name', '')} {platform.get('slug', '')}".lower()
    for k, cid in CHAIN_IDS.items():
        if k in name:
            return cid
    return None


def _f(v) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fetch(identity: Dict[str, Any], trace: Optional[ApiTrace] = None) -> Dict[str, Any]:
    contract = identity.get("contract_address")
    chain = chain_id_for(identity.get("platform"))
    if not contract or not chain:
        return {"status": DATA_UNAVAILABLE, "provider": "GoPlus",
                "reason": "No EVM contract on a chain GoPlus covers (native coins and non-EVM tokens are not scanned)."}
    url = f"https://api.gopluslabs.io/api/v1/token_security/{chain}"
    t0 = time.time()
    try:
        res = get_with_retry(url, params={"contract_addresses": contract}, timeout=8)
        if trace:
            trace.record("GoPlus Security", "/api/v1/token_security/{chain_id}", params={"chain_id": chain, "contract": contract},
                         http_status=res.status_code, ok=res.status_code == 200, elapsed_ms=int((time.time() - t0) * 1000))
        body = res.json()
        r = (body.get("result") or {}).get(contract.lower())
        if not r:
            return {"status": DATA_UNAVAILABLE, "provider": "GoPlus", "reason": body.get("message") or "Token not indexed."}
        holders = r.get("holders") or []
        top10 = sum(_f(h.get("percent")) or 0 for h in holders[:10]) * 100 if holders else None
        return {
            "status": ONCHAIN_VERIFIED, "provider": "GoPlus", "chain_id": chain,
            "url": f"https://gopluslabs.io/token-security/{chain}/{contract}",
            "honeypot": r.get("is_honeypot") == "1" if r.get("is_honeypot") is not None else None,
            "buy_tax": _f(r.get("buy_tax")), "sell_tax": _f(r.get("sell_tax")),
            "is_mintable": r.get("is_mintable") == "1" if r.get("is_mintable") is not None else None,
            "is_open_source": r.get("is_open_source") == "1" if r.get("is_open_source") is not None else None,
            "is_proxy": r.get("is_proxy") == "1" if r.get("is_proxy") is not None else None,
            "transfer_pausable": r.get("transfer_pausable") == "1" if r.get("transfer_pausable") is not None else None,
            "cannot_sell_all": r.get("cannot_sell_all") == "1" if r.get("cannot_sell_all") is not None else None,
            "owner_change_balance": r.get("owner_change_balance") == "1" if r.get("owner_change_balance") is not None else None,
            "holder_count": int(_f(r.get("holder_count")) or 0) or None,
            "top10_holder_pct": round(top10, 2) if top10 is not None else None,
            "lp_holder_count": int(_f(r.get("lp_holder_count")) or 0) or None,
        }
    except Exception as e:
        if trace:
            trace.record("GoPlus Security", "/api/v1/token_security/{chain_id}", ok=False, error=str(e)[:160])
        return {"status": DATA_UNAVAILABLE, "provider": "GoPlus", "reason": f"Request failed: {str(e)[:120]}"}
