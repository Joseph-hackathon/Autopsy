"""Offline tests for Stock Autopsy strategy parsing and weight capping."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from stocks import index_builder, strategy  # noqa: E402

U = [{"ticker": t, "name": n} for t, n in [("NVDA", "NVIDIA Corporation"), ("INTC", "Intel Corporation"), ("TSLA", "Tesla Inc."),
                                            ("AAPL", "Apple Inc."), ("PM", "Philip Morris International"), ("KO", "Coca-Cola")]]


def test_parse_numbers_and_polarity():
    c = strategy.parse("Build a 10-stock AI and semiconductor index, max 15% per stock, keep 10% cash, exclude Intel, conservative", U)
    assert (c["holdings"], c["max_weight_pct"], c["cash_reserve_pct"], c["risk_profile"]) == (10, 15.0, 10.0, "conservative")
    assert c["exclude_tickers"] == ["INTC"] and "Semiconductors" in c["include_sectors"] and "ai" in c["themes"]


def test_include_clause_not_swallowed_by_exclusion():
    c = strategy.parse("aggressive growth, avoid crypto and EVs, include Tesla and Apple, 12 holdings", U)
    assert c["include_tickers"] == ["AAPL", "TSLA"]
    assert c["exclude_sectors"] == ["Automotive & EV", "Crypto-linked"]
    assert c["weighting"] == "score"


def test_tobacco_is_a_name_not_a_sector():
    c = strategy.parse("healthcare and consumer staples, no tobacco, 8 stocks", U)
    assert c["exclude_tickers"] == ["PM"] and "Consumer Staples" in c["include_sectors"]


def test_infeasible_cap_raises_holdings():
    c = strategy.validate({**strategy.DEFAULTS, "holdings": 4, "max_weight_pct": 10}, [])
    assert c["holdings"] == 10 and c["notes"]


def test_cap_weights_respects_stock_and_sector_caps():
    raw = {"A": 10, "B": 1, "C": 1, "D": 1}
    sec = {"A": "X", "B": "X", "C": "Y", "D": "Z"}
    w = index_builder.cap_weights(raw, sec, 90.0, 35.0, 50.0)
    assert max(w.values()) <= 35.0 + 1e-6
    assert w["A"] + w["B"] <= 50.0 + 1e-6
    assert abs(sum(w.values()) - 90.0) < 1e-6


def test_stock_cap_phrasings():
    cases = {
        "10 AI stocks, max 15% each, keep 10% cash": 15,
        "no more than 12% in any one stock": 12,
        "cap each position at 8%": 8,
        "limit any single holding to 10%": 10,
        "no stock above 7%": 7,
        "8 names, 12.5% each": 12.5,
        "max 10%, 20% cash": 10,
    }
    for text, cap in cases.items():
        assert strategy.parse(text, U)["max_weight_pct"] == cap, text


def test_sector_cap_phrasings_do_not_become_stock_caps():
    c = strategy.parse("15% max per stock and 30% max per sector", U)
    assert c["max_weight_pct"] == 15 and c["max_sector_pct"] == 30
    c = strategy.parse("max 30% in any sector", U)
    assert c["max_sector_pct"] == 30 and c["max_weight_pct"] == strategy.DEFAULTS["max_weight_pct"]
