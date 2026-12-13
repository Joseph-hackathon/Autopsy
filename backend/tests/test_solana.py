"""Offline tests for the Solana side of Stock Autopsy: mint state, fair value, issuer choice, insights and execution quotes."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from stocks import coingecko, market_data, solana, strategy, tape  # noqa: E402

NOW = time.time()


def _mint(multiplier, new=None, at=0, paused=False, delegate=True, supply="1000000000", decimals=8):
    ext = [{"extension": "scaledUiAmountConfig", "state": {"multiplier": str(multiplier), "newMultiplier": str(new or multiplier),
                                                          "newMultiplierEffectiveTimestamp": at}},
           {"extension": "pausableConfig", "state": {"authority": "A", "paused": paused}}]
    if delegate:
        ext.append({"extension": "permanentDelegate", "state": {"delegate": "D"}})
    return {"owner": solana.TOKEN_2022, "data": {"parsed": {"info": {"decimals": decimals, "supply": supply, "mintAuthority": "M",
                                                                     "freezeAuthority": "F", "extensions": ext}}}}


def test_mint_state_reads_multiplier_pause_and_delegate(monkeypatch):
    accounts = {"past": _mint(1.0017, 1.0028, int(NOW) - 60), "future": _mint(1.005, 1.0075, int(NOW) + 86400, paused=True, delegate=False)}
    monkeypatch.setattr(solana, "_rpc", lambda m, p: {"value": [accounts[k] for k in p[0]]})
    s = solana.mint_state(["past", "future"])
    assert s["past"]["multiplier"] == 1.0028 and s["past"]["pending_multiplier"] is None  # the scheduled change already applies
    assert s["future"]["multiplier"] == 1.005 and s["future"]["pending_multiplier"]["multiplier"] == 1.0075
    assert s["future"]["paused"] and not s["future"]["permanent_delegate"] and s["past"]["permanent_delegate"]
    assert s["past"]["supply"] == 10.0 and s["past"]["token_program"] == "Token-2022"


def _universe(monkeypatch, liq_x=3_000_000, liq_on=2_000, dex_x=128.0, quote=127.5):
    coins = {"xstocks-ecosystem": [{"id": "nvidia-xstock", "symbol": "nvdax", "name": "NVIDIA xStock", "image": "i", "current_price": 128,
                                    "market_cap": 1e8, "total_volume": 2e6}],
             "ondo-tokenized-assets": [{"id": "nvidia-ondo", "symbol": "nvdaon", "name": "NVIDIA (Ondo Tokenized)", "image": "i",
                                        "current_price": 129, "market_cap": 1e6, "total_volume": 10}]}
    monkeypatch.setattr(coingecko, "category_coins", lambda cat: coins[cat])
    monkeypatch.setattr(coingecko, "platforms", lambda: {"nvidia-xstock": {"solana": "MintX"}, "nvidia-ondo": {"solana": "MintOn"}})
    monkeypatch.setattr(coingecko, "onchain_tokens", lambda net, a: {
        "mintx": {"price_usd": dex_x, "liquidity_usd": liq_x, "volume_24h_usd": 1e6},
        "minton": {"price_usd": 140.0, "liquidity_usd": liq_on, "volume_24h_usd": 5}})
    monkeypatch.setattr(solana, "mint_state", lambda mints: {m: {"multiplier": 1.002, "decimals": 8, "supply": 100.0, "paused": False,
                                                                 "pausable": True, "permanent_delegate": True} for m in mints})
    monkeypatch.setattr(market_data, "quotes", lambda t: {"NVDA": {"price": quote}})
    monkeypatch.setattr(solana, "sector_of", lambda t: {x: "Semiconductors" for x in t})
    solana._cache.pop("tokens", None)


def test_fair_value_premium_only_on_real_pools(monkeypatch):
    _universe(monkeypatch)
    rows = {r["symbol"]: r for r in solana.issuer_tokens(force=True)["tokens"]}
    x, on = rows["NVDAx"], rows["NVDAon"]
    assert x["fair_value_usd"] == round(127.5 * 1.002, 4)
    assert abs(x["premium_pct"] - (128.0 / (127.5 * 1.002) - 1) * 100) < 1e-3 and x["depth"] == "deep"
    assert on["premium_pct"] is None and on["depth"] == "none"  # a $2k pool is not a price


def test_stock_holds_the_deepest_issuer_token(monkeypatch):
    _universe(monkeypatch, liq_x=1_000, liq_on=500_000)
    s = solana.stocks(force=True)
    assert len(s) == 1 and s[0]["symbol"] == "NVDAon" and s[0]["solana_market"]["alternatives"][0]["symbol"] == "NVDAx"


def test_strategy_reads_network_and_premium_limit():
    c = strategy.parse("10 tech stocks on Solana, only stocks tradable on Solana, within 1% of fair value", [])
    assert c["network"] == "solana" and c["require_base_market"] and c["max_premium_pct"] == 1.0
    assert strategy.parse("premium under 0.5%, 8 stocks", [])["max_premium_pct"] == 0.5
    assert strategy.validate({**strategy.DEFAULTS, "network": "ethereum"})["network"] == "base"


def _row(sym, issuer, liq, prem, sector="Semiconductors", pending=None):
    return {"symbol": sym, "ticker": sym.rstrip("xon").upper() if issuer != "coinbase" else sym[:-1], "issuer": issuer,
            "liquidity_usd": liq, "volume_24h_usd": liq / 2, "has_dex_market": liq >= solana.MIN_DEPTH_USD, "premium_pct": prem,
            "dex_price_usd": 100 * (1 + (prem or 0) / 100), "underlying_price": 100.0, "multiplier": 1.0, "fair_value_usd": 100.0,
            "sector": sector, "turnover": 0.5,
            "state": {"pausable": True, "permanent_delegate": issuer == "xstocks", "pending_multiplier": pending}}


def test_insights_cite_real_rows():
    rows = [_row("NVDAx", "xstocks", 4e6, 0.2), _row("TSLAx", "xstocks", 2e6, 1.0, "Automotive & EV"),
            _row("MSTRx", "xstocks", 8e5, 3.0, "Crypto-linked"), _row("CRCLx", "xstocks", 9e5, 3.1, "Crypto-linked"),
            _row("SPYx", "xstocks", 2.5e6, 0.4, "Funds & ETFs"), _row("QQQx", "xstocks", 1.7e6, 0.1, "Funds & ETFs"),
            _row("AAPLx", "xstocks", 6e5, -0.3, "Technology Hardware",
                 {"multiplier": 1.004, "effective_at": "2026-12-20T00:00:00Z"}),
            _row("NVDAon", "ondo", 2e3, None)]
    rows[-1]["ticker"] = "NVDA"
    iss = tape._issuers(rows, {"xstocks": "xStocks", "ondo": "Ondo"})
    ins = {i["id"]: i for i in tape.insights(rows, "solana", False, iss, solana.MIN_DEPTH_USD)}
    assert ins["deepest"]["tickers"] == ["NVDAx"]
    assert "Ondo" in ins["issuers"]["title"] and "0 of 1 tokens have a real pool" in ins["issuers"]["body"]
    assert ins["premium-above"]["tickers"] == ["CRCLx"] and ins["premium-below"]["tickers"] == ["AAPLx"]
    assert ins["sector"]["title"].startswith("Crypto-linked")
    assert ins["same-stock"]["tickers"] == ["NVDAx", "NVDAon"]
    assert "can be frozen" in ins["controls"]["title"] and "AAPLx" in ins["controls"]["body"]


def test_jupiter_quote_reports_impact_and_effective_price(monkeypatch):
    class R:
        status_code = 200

        def json(self):
            return {"outAmount": "781696110", "priceImpactPct": "0.0034",
                    "routePlan": [{"swapInfo": {"label": "Raydium CLMM"}}, {"swapInfo": {"label": "Raydium CLMM"}}]}
    monkeypatch.setattr(solana.requests, "get", lambda *a, **k: R())
    q = solana.jupiter_quote("BUY", "MintX", 8, 1000.0, 0)
    assert q["price_impact_pct"] == 0.34 and q["route"] == ["Raydium CLMM"]
    assert q["effective_price_usd"] == round(1000 / 7.8169611, 4) and q["swap_url"].endswith("USDC-MintX")


def test_wallet_combines_issuers_in_held_token_units(monkeypatch):
    _universe(monkeypatch)
    solana.issuer_tokens(force=True)
    accts = [{"account": {"data": {"parsed": {"info": {"mint": m, "tokenAmount": {"amount": a, "decimals": 8}}}}}}
             for m, a in (("MintX", "200000000"), ("MintOn", "100000000"), ("Other", "5"))]
    monkeypatch.setattr(solana, "_rpc", lambda m, p: {"value": accts})
    w = solana.wallet_balances("So11111111111111111111111111111111111111112")
    assert round(w["balances"]["NVDA"], 6) == 3.0 and len(w["tokens"]) == 2


def test_saved_list_keeps_the_universe_whole_when_coingecko_rate_limits(monkeypatch):
    _universe(monkeypatch)

    def limited(cat):
        raise RuntimeError("429 Too Many Requests")
    monkeypatch.setattr(coingecko, "category_coins", limited)
    monkeypatch.setattr(solana, "_cache", {"saved": {"saved_at": "2026-12-13", "tokens": [
        {"issuer": "xstocks", "coingecko_id": "nvidia-xstock", "symbol": "NVDAx", "ticker": "NVDA", "name": "NVIDIA", "mint": "MintX",
         "icon_url": None, "cg_volume_24h_usd": 2e6, "cg_market_cap_usd": 1e8}]}})
    d = solana.issuer_tokens(force=True)
    assert [r["symbol"] for r in d["tokens"]] == ["NVDAx"] and d["tokens"][0]["liquidity_usd"] == 3_000_000
    assert d["coverage"]["token_lists"]["xstocks"] == "saved 2026-12-13"


def test_fill_check_is_cached_per_mint(monkeypatch):
    calls = []

    def quote(action, mint, decimals, usd, units):
        calls.append(mint)
        return {"available": True, "price_impact_pct": 30.1 if mint == "Thin" else 0.1}
    monkeypatch.setattr(solana, "jupiter_quote", quote)
    solana._cache.clear()
    got = solana.fill_checks([{"mint": "Deep", "decimals": 8}, {"mint": "Thin", "decimals": 8}])
    assert got["Thin"]["price_impact_pct"] > solana.FILL_MAX_IMPACT_PCT >= got["Deep"]["price_impact_pct"]
    solana.fill_check("Deep", 8)
    assert calls.count("Deep") == 1


def test_coingecko_plan_is_detected_from_the_key(monkeypatch):
    class R:
        def __init__(self, code):
            self.status_code = code
    monkeypatch.setenv("COINGECKO_API_KEY", "CG-test")
    monkeypatch.delenv("COINGECKO_API_PLAN", raising=False)
    monkeypatch.setattr(coingecko, "_cache", {})
    monkeypatch.setattr(coingecko.requests, "get", lambda url, **k: R(200 if "pro-api" not in url else 400))
    assert coingecko.source() == "CoinGecko API (Demo)" and coingecko.keyed()
    monkeypatch.setattr(coingecko, "_cache", {})
    monkeypatch.setattr(coingecko.requests, "get", lambda url, **k: R(401))
    assert coingecko.source() == "CoinGecko public API" and not coingecko.keyed()


def test_errors_never_carry_secrets(monkeypatch):
    from stocks.redact import clean
    monkeypatch.setenv("SOLANA_RPC_URL", "https://mainnet.helius-rpc.com/?api-key=abcd1234secret")
    monkeypatch.setenv("COINGECKO_API_KEY", "CG-supersecretvalue")
    e = RuntimeError("HTTPSConnectionPool(host='x'): url: /?api-key=abcd1234secret failed; header CG-supersecretvalue")
    out = clean(e, 500)
    assert "abcd1234secret" not in out and "CG-supersecretvalue" not in out and "***" in out
    assert clean("GET https://h/p?token=zzz&x=1") == "GET https://h/p?token=***&x=1"


def test_public_reads_are_cached_and_private_routes_are_not():
    from fastapi.testclient import TestClient
    from main import app
    c = TestClient(app)
    r = c.get("/api/health")
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"
    r = c.get("/api/stocks/universe?network=nope")
    assert "s-maxage" not in r.headers.get("cache-control", "")  # errors are never cached
