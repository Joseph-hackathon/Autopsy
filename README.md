# Autopsy 3.0 — Forensic Intelligence Engine

**We don't predict which crypto will fail. We reconstruct why it does.**

Autopsy is a deterministic, multi-source pipeline that investigates failing and distressed digital assets. 3.0 turns it from a point-in-time diagnosis into **continuous forensic intelligence**: it separates market-wide stress from project-specific decay, tracks DEX liquidity over time, and rebuilds a time-ordered, source-linked evidence chain.

The same engine also powers **Stock Autopsy**, a custom-index, portfolio and market-analytics tool for tokenized stocks on **Base** and **Solana** (`/stocks`).

| | |
|---|---|
| **Live demo** | https://autopsy-web-xi.vercel.app (crypto) · https://autopsy-web-xi.vercel.app/stocks (Base) · https://autopsy-web-xi.vercel.app/stocks?net=solana (Solana) |
| **API** | https://autopsy-api.vercel.app · same origin: `/api/investigate`, `/api/report`, `/api/overview`, `/api/watchlist`, `/api/monitor/*`, `/api/stocks/*`, `/api/health` |
| **Stack** | Next.js 16 · FastAPI (Python) · SQLAlchemy (Postgres or SQLite) · Vercel |
| **Data: crypto forensics** | CoinMarketCap Pro API · DexScreener · GoPlus Security · DefiLlama |
| **Data: Stock Autopsy** | Coinbase Tokenized Stocks API · BaseStonk · Base RPC (Base) · CoinGecko + GeckoTerminal on-chain · Solana RPC · Jupiter (Solana) |

---

## What 3.0 adds

| Capability | What it does | Where |
|---|---|---|
| **Global Market Contagion Analysis** | Global stress index, top-200 breadth, asset vs BTC/ETH/market-median relative performance, sector peers by CMC tag, correlation matrix, and a classification: *market-wide / sector / project-specific*. | `backend/market_context.py` · **Market** tab |
| **Liquidity Death & Capital Flight Tracking** | Every investigation stores timestamped DEX pool snapshots. Liquidity/volume changes, pool concentration (HHI), price-adjusted change, fitted drain rate, and conservative/accelerated exhaustion **scenarios**, shown only when stored history supports them. | `backend/liquidity.py`, `backend/storage.py` · **Liquidity** tab |
| **Failure Propagation Graph 2.0** | Nodes carry observation window, collection time, source, method, status; edges are labelled *observed / correlated / inferred / confirmed*. Interactive, filterable, exportable. | `backend/evidence_graph.py` · **Failure Graph** tab |
| **Continuous Monitoring** | Per-browser watchlists, daily scheduled snapshots (Vercel Cron) plus on-demand runs, threshold events that name the metric, baseline time and source. | `backend/monitoring.py` · **Monitor** tab |
| **Evidence-Based AI Investigator** | The model sees only engine outputs and evidence IDs, must cite `[E#]`, cannot change scores; answers citing unknown evidence are discarded. Deterministic fallback when no key. | `backend/doctor_agent.py` · **AI Terminal**, report |
| **Data provenance** | Every value is `LIVE_DATA`, `ONCHAIN_VERIFIED`, `HISTORICAL_DATA`, `CURATED_RECORD`, `ESTIMATED` or `DATA_UNAVAILABLE`. Only the first four can move a score. Missing organs show **N/A** and are excluded; the verdict reports data coverage. | `backend/provenance.py`, `backend/score_engine.py` |

### Integrity changes from 2.0

2.0 filled gaps with generated numbers: random DEX liquidity, holders and security flags; synthetic quotes; a fixed −18.5% "market benchmark"; formula-made revenue/cost; constant "lead days" in the evidence chain; "wash trading" claims from estimated transaction counts. 3.0 removes all of these:

- DEX pools are discovered by contract (DexScreener) and priced by the CMC DEX API v4 (`/v4/dex/pairs/quotes/latest`) wherever CMC indexes the pool, falling back to DexScreener figures, labelled per pool; security and holders from GoPlus; otherwise **unavailable**.
- The counterfactual benchmark is the measured CMC market median / BTC for the same window.
- Chain TVL is only used when the asset *is* that chain's token (2.0 gave every Ethereum token Ethereum's TVL).
- On-chain transaction counts remain visible as **ESTIMATE** and never enter a score.
- The Terminal Death Score is documented as a severity index, **not** a probability.

---

## CoinMarketCap integration

| Endpoint | Use | Status |
|---|---|---|
| `/v1/cryptocurrency/map` | Identity, rank disambiguation, contract address | existing (2.0) |
| `/v1/cryptocurrency/info` | Metadata, links | existing (2.0) |
| `/v2/cryptocurrency/quotes/latest` | Asset quotes; **3.0:** multi-asset BTC/ETH benchmarks, market-pair count, listing date | existing, new use |
| `/v1/global-metrics/quotes/latest` | Global market cap, volume, dominance → stress index | **new in 3.0** |
| `/v1/cryptocurrency/listings/latest` | Top-200 breadth, sector peers | **new in 3.0** |
| `/v2/cryptocurrency/ohlcv/historical` | 90d daily series → correlation matrix, change-point detection | **new in 3.0** (plan-dependent) |
| `/v4/dex/pairs/quotes/latest` | Live liquidity, volume, price and trade counts for each discovered DEX pool | **new in 3.0** |

Every call is logged per investigation (`api_trace`: endpoint, HTTP status, credits, latency; keys never logged) and shown in the **Methodology** tab, which marks new vs existing integrations. Without `CMC_API_KEY`, quotes fall back to CoinMarketCap's public asset page and the 3.0 market-context features report `DATA_UNAVAILABLE`.

---

## Stock Autopsy (Base)

`/stocks`: build your own index from the tokenized stocks live on Base, understand its risk, manage the portfolio.

Pick the market (**Base** or **Solana**) at the top of the page, above the steps. Each network and step has its own address (`?net=solana&step=market`), so links can be shared and Back / Forward work.

1. **Strategy in plain language** ("10-stock AI and semiconductor index, max 15% per stock, keep 10% cash, exclude Intel, conservative") → validated constraints: holdings, stock/sector caps, cash reserve, weighting, risk profile, include/exclude sectors, tickers and themes. Deterministic parser; OpenAI fills gaps when configured, re-validated against the same bounds.
2. **Index construction**: universe and contracts from the Coinbase Tokenized Stocks API; eligibility screen with a reason for every excluded token; momentum / quality / low-vol factor scores by risk profile; equal, inverse-volatility or score weighting with iterative stock and sector caps; validation report; risk (volatility, beta vs SPY, HHI); in-sample backtest vs SPY (labelled with its biases); per-holding forensic flags (distressed, falling knife, high volatility, deep drawdown). On-chain depth on Base comes from the BaseStonk public API (Chainlink-priced pairs and pool liquidity; read-only, no key), so the index can tell which stocks actually trade on chain.
3. **Portfolio**: read holdings from any Base address (read-only `balanceOf` across every tokenized-stock contract via JSON-RPC batch) or enter them manually; exposure, risk, drift vs the index, and a rebalancing plan. Connecting a browser wallet asks it to switch to Base (chain 8453). Each proposed trade is approved by the user, links to its token contract on BaseScan, and exports as CSV with contract addresses for execution with the user's tokenized-stock provider. Where Bankr trades the token on Base, the plan also gives a ready-to-paste instruction for the user's own Bankr agent. Autopsy never signs or executes trades. Coinbase tokenized stocks are available only to eligible persons outside the US.

Code: `backend/stocks/` (`basestonk.py` for Base on-chain markets) · UI: `frontend/src/app/stocks/page.tsx`.

## Stock Autopsy on Solana (CoinGecko)

The same `/stocks` product now runs on Solana: choose **Solana** in the market picker above the steps (or open `/stocks?net=solana`). Every step works on both networks: strategy, index, portfolio and the new **Market** step.

**What it covers.** Every tokenized stock with a Solana mint listed by CoinGecko: 574 tokens across 488 stocks from two issuers, xStocks (Backed Finance) and Ondo Global Markets. Where a stock has tokens from both issuers, Autopsy holds the one with the deeper DEX liquidity.

**Market (analytics).** A live read of the on-chain stock market, recomputed every few minutes:

- DEX liquidity, 24h volume, issuer split and the gap between each token's DEX price and its **fair value**: the underlying stock price × the token's on-chain multiplier.
- Findings written from the data, each with the numbers behind it: the deepest token, liquidity concentration, tokens trading above or below fair value, sectors running ahead of their stocks, stocks listed by both issuers, and issuer controls (pause switch, permanent delegate, scheduled multiplier changes).
- A filterable, sortable table of every token, with copy and share actions.

**Index on Solana.** Plain-language rules gain a fair-value limit ("within 1% of fair value"). "Only tradable" on Solana means a pool of at least $10k *and* a Jupiter quote that fills a $1,000 buy within 2% price impact, so a pool that looks deep but is thin near the price is excluded with the reason shown.

**Portfolio on Solana.** Read any Solana address (read-only Token-2022 balances; holdings from both issuers of the same stock are combined) or connect Phantom or Solflare read-only. Each proposed trade shows its Jupiter price impact and opens Jupiter with the pair filled in. Autopsy never signs or moves funds. xStocks and Ondo tokens are not offered to US persons.

**Research on Solana.** Each stock adds its tokens, DEX pools, issuer controls and a 30-day tracking record: the token's price at each US close against close × multiplier.

### How the CoinGecko API is used

CoinGecko powers Stock Autopsy only. The crypto forensic engine (investigations, organ scores, contagion, liquidity tracking, failure graph, monitoring) runs on CoinMarketCap, DexScreener, GoPlus and DefiLlama and makes no CoinGecko calls.

| Endpoint | Used for |
|---|---|
| `/coins/markets?category=xstocks-ecosystem`, `ondo-tokenized-assets` | The token universe: names, icons, CoinGecko volume and market cap |
| `/coins/list?include_platform=true` | Solana mint address of each token |
| On-chain `/networks/solana/tokens/multi/{addresses}` | DEX price, liquidity and 24h volume for every mint, in batches of 30 |
| On-chain `/networks/solana/tokens/{address}/pools` | The pools behind a token (DEX, pair, liquidity, volume) |
| On-chain `/networks/solana/pools/{pool}/ohlcv/hour` | Hourly token prices for the tracking record when coin history is unavailable |
| `/coins/{id}/market_chart` | Hourly token price history for the tracking record |
| On-chain `/networks/base/tokens/multi/{addresses}` | Price and volume of the Base tokens in the Base market view |

With `COINGECKO_API_KEY` set the plan is detected from the key (Pro or Demo; force it with `COINGECKO_API_PLAN=pro|demo`) and every token is priced on each refresh. Without a key the public endpoints are used: the most active tokens are priced first and the page states how many were covered.

### How Solana is used

- **Mint state over RPC** (`getMultipleAccounts`, `jsonParsed`): supply, decimals and Token-2022 extensions for every mint: the scaled UI amount multiplier (dividends and splits, including scheduled changes), pause state, permanent delegate, freeze and mint authority. Fair value uses this multiplier.
- **Wallet reads** (`getTokenAccountsByOwner` on the Token-2022 program).
- **Jupiter quotes** for price impact and the fill test, and swap links for execution in the user's own wallet.

### Run it

No extra setup is needed: the Solana views work keyless. For full coverage add to `backend/.env` (or the Vercel project of the API): `COINGECKO_API_KEY`, and optionally `COINGECKO_API_PLAN` (`pro` or `demo`), `SOLANA_RPC_URL` and `JUPITER_API_KEY`.

Code: `backend/stocks/solana.py`, `coingecko.py`, `tape.py` · tests: `backend/tests/test_solana.py`.

---

## Run locally

```bash
git clone https://github.com/Joseph-hackathon/Autopsy.git
cd Autopsy

# API
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # add CMC_API_KEY, OPENAI_API_KEY (optional), DATABASE_URL (optional)
uvicorn main:app --reload --port 8010
python -m pytest tests            # offline tests

# Web (second terminal)
cd frontend
npm install
npm run dev                       # http://localhost:3000, proxies /api/* to API_URL (default http://127.0.0.1:8010)
```

Without `DATABASE_URL` the API stores snapshots in a local SQLite file (`backend/autopsy_snapshots.db`, git-ignored).

---

## Reliability and security

- **Edge caching.** Public read endpoints (`/api/stocks/universe`, `market`, `quote`, `chart`, `research`, `/api/overview`, `/api/cases`) are cached at the CDN for 2 minutes and served stale for up to 15 minutes while they refresh, so a visitor never waits on a cold function or a slow upstream. Per-user routes (watchlists, monitors, every POST) are `no-store`.
- **Weak connections.** The web app's data loads (`frontend/src/lib/getJSON.ts`) have a time limit and retry network errors, timeouts, rate limits and 5xx with backoff. A failed Market load offers **Try again** and retries on its own when the device comes back online.
- **No secrets in errors.** Error text sent to clients is scrubbed of API keys and key-like URL parameters (`backend/stocks/redact.py`). `/api/health` reports only whether each key is set.
- **Headers.** The API sets `nosniff` and `no-referrer`; every page adds `X-Frame-Options`, a referrer policy and a Permissions-Policy that turns off camera, microphone, location and payment.

---

## Deploy (Vercel only)

Two Vercel projects from this repo:

| Project | Root directory | Environment variables |
|---|---|---|
| `autopsy-api` | `backend` | `CMC_API_KEY`, `OPENAI_API_KEY`, `DATABASE_URL` (Postgres, e.g. Neon from the Vercel Marketplace), `CRON_SECRET`; optional for Stock Autopsy: `COINGECKO_API_KEY`, `COINGECKO_API_PLAN`, `BASE_RPC_URL`, `SOLANA_RPC_URL`, `JUPITER_API_KEY` |
| `autopsy-web` | `frontend` | `API_URL` = the `autopsy-api` production URL (https://autopsy-api.vercel.app) |

- Vercel detects the FastAPI `app` in `backend/main.py`.
- `backend/vercel.json` schedules `GET /api/monitor/cron` daily; Vercel sends `Authorization: Bearer $CRON_SECRET`.
- Without `DATABASE_URL`, snapshots live in `/tmp` and are lost between cold starts. `GET /api/health` shows the storage mode and which keys are set (true/false only).

---

## Architecture

```
Next.js (frontend)  ──/api/*──▶  FastAPI (backend)
                                   ├─ agent_tools.py        orchestration + api_trace
                                   ├─ cmc_api.py / cmc_pro.py  CoinMarketCap (2.0 baseline / 3.0 endpoints)
                                   ├─ market_context.py     contagion analysis
                                   ├─ liquidity.py          pools, snapshots, drain scenarios
                                   ├─ security_provider.py  GoPlus contract + holder scan
                                   ├─ score_engine.py       provenance-aware 8-organ scoring
                                   ├─ evidence_graph.py     Failure Propagation Graph 2.0
                                   ├─ monitoring.py         watchlists, scheduled snapshots, events
                                   ├─ doctor_agent.py       citation-checked AI investigator
                                   ├─ storage.py            snapshots, investigations, watchlists, events
                                   └─ stocks/               Stock Autopsy
                                        ├─ index_builder.py, strategy.py, portfolio.py   index, rules, rebalancing
                                        ├─ basestonk.py        Base on-chain markets + Bankr handoff
                                        ├─ coingecko.py        CoinGecko / GeckoTerminal client
                                        ├─ solana.py           mints, Token-2022 state, wallets, Jupiter
                                        ├─ tape.py             Market step analytics (Base + Solana)
                                        └─ redact.py           strips keys from error text
```

## Known limitations

- Market contagion and CMC DEX quotes need a CMC Pro key. `/v2/cryptocurrency/ohlcv/historical` is not included in the current plan (403), so the correlation matrix is shown as a labelled return-profile similarity and change-point detection uses quote windows.
- CMC DEX quotes cover the pools CMC indexes; other pools keep DexScreener figures and are labelled as such.
- Liquidity trends need stored history (≥3 snapshots over ≥12h); a fresh deployment starts empty.
- On-chain transaction counts are estimates (no explorer API yet) and are excluded from scoring.
- Sector tags for tokenized stocks are a static, Autopsy-maintained map; new listings default to "Other".
- The Stock Autopsy backtest is in-sample and illustrative.
- Without a CoinGecko key, only the most active Solana stock tokens are priced on each refresh; the Market step states the coverage.

## Team

**Joseph-hackathon** · [github.com/Joseph-hackathon](https://github.com/Joseph-hackathon)
