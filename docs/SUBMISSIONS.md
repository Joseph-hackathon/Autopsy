# Submission notes

## 1. CoinMarketCap API Hackathon — Autopsy 3.0

**Track:** Data and Visualisation (secondary fit: AI Agents and Automation).

### Baseline vs new work (for reviewers)

| | Before this hackathon (2.0) | Built for 3.0 |
|---|---|---|
| CMC endpoints | `/v1/cryptocurrency/map`, `/v1/cryptocurrency/info`, `/v2/cryptocurrency/quotes/latest` | `/v1/global-metrics/quotes/latest`, `/v1/cryptocurrency/listings/latest`, `/v2/cryptocurrency/ohlcv/historical`, `/v4/dex/spot-pairs/latest`, multi-asset use of `/v2/.../quotes/latest` |
| Modules | `cmc_api.py`, `score_engine.py`, `forensic_telemetry.py`, `aif_framework.py` | `cmc_pro.py`, `market_context.py`, `liquidity.py`, `storage.py`, `evidence_graph.py`, `monitoring.py`, `security_provider.py`, `provenance.py`; scoring, AIF engines and AI investigator reworked |
| UI | Overview, Evidence, AIF, Methodology, AI terminal | Market, Liquidity, Failure Graph, Monitor tabs; Methodology with live API trace and NEW/EXISTING endpoint marking; real landing stats |

The Methodology tab shows, for each investigation, every upstream call with HTTP status and credit count. 2.0's DEX/security values were generated, not fetched from CMC; 3.0 replaces them with real sources and says so.

Before submitting, confirm with the organizers in writing that an incremental integration on an existing project meets the new-integration rule (spec §12.4).

### Demo script (≈3 min)

1. Search a deteriorating token. Show identity resolution (CMC id, contract).
2. **Market** tab: stress index, relative performance vs BTC/ETH/market median, classification (e.g. *project-specific deterioration*).
3. **Liquidity** tab: pools, concentration, stored-snapshot changes, drain scenarios.
4. **Failure Graph**: click nodes, show source, timestamps, relationship labels; export JSON.
5. **Download report**: evidence-cited narrative + chronological evidence chain.
6. **Methodology**: API trace, new vs existing endpoints, organ rules, data-coverage figure.

Tip: add the demo tokens to a watchlist a day early so the liquidity history and monitoring events exist on camera.

### Checklist

- [ ] `CMC_API_KEY` set on the API project; `/api/health` shows `true`
- [ ] `DATABASE_URL` set (persistent snapshots) and `CRON_SECRET` set
- [ ] Demo tokens on a watchlist ≥24h before recording
- [ ] Public repo updated; no secrets committed
- [ ] Demo video recorded; X post published; URL added to the DoraHacks BUIDL

## 2. Base "Stocksmaxxing" — Stock Autopsy

**Fits:** *Programmable Stock Markets* (custom portfolios and indexes), with *Agentic Stock Finance* as the research-to-portfolio angle. (The tracks in the brief, "3.1 Build-your-own Stock Indexes" and "2.2 Research-to-Portfolio Agents", do not appear under those names on the quest page; check the submission form.)

**Deadline:** the official rules say 11:59 PM UTC, **12 December 2026**. The team is targeting 4 December.

**Required:** a public X post with a video demo tagging @buildonbase, plus the official submission form with the post link and track(s). Projects that enable trading for US users are not eligible. Stock Autopsy does not execute trades; it builds indexes, reads Base wallets and produces rebalancing plans.

### What integrates with Base

- Universe, contract addresses, multipliers, supply and NAV from the Coinbase Tokenized Stocks API (`api.coinbase.com/v1/tokenized-stocks`).
- Wallet holdings read on-chain from Base mainnet (`balanceOf` on every tokenized-stock contract, JSON-RPC batch).
- Token price = underlying price × on-chain multiplier, per Base's integration guide.

### Demo script (≈2 min)

1. `/stocks`: type a strategy in plain language → show parsed, editable rules.
2. Build: holdings with Base contract links, validation checks, sector exposure, risk, backtest vs SPY, Autopsy flags.
3. Show the ineligible list with reasons (zero supply, private, excluded).
4. Connect a wallet or paste a Base address → positions, drift, rebalancing plan.
