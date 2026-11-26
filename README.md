# Autopsy 3.0 — Forensic Intelligence Engine

**We don't predict which crypto will fail. We reconstruct why it does.**

Autopsy is a deterministic, multi-source pipeline that investigates failing and distressed digital assets. 3.0 turns it from a point-in-time diagnosis into **continuous forensic intelligence**: it separates market-wide stress from project-specific decay, tracks DEX liquidity over time, and rebuilds a time-ordered, source-linked evidence chain.

The same engine also powers **Stock Autopsy**, a custom-index and portfolio tool for Coinbase tokenized stocks on Base (`/stocks`).

| | |
|---|---|
| **Live demo** | https://autopsy-web-xi.vercel.app (crypto) · https://autopsy-web-xi.vercel.app/stocks (Base) |
| **API** | https://autopsy-api.vercel.app · same origin: `/api/investigate`, `/api/report`, `/api/overview`, `/api/watchlist`, `/api/monitor/*`, `/api/stocks/*`, `/api/health` |
| **Stack** | Next.js 16 · FastAPI (Python) · SQLAlchemy (Postgres or SQLite) · Vercel |
| **Data** | CoinMarketCap Pro API · DexScreener · GoPlus Security · DefiLlama · Coinbase Tokenized Stocks API · Base RPC |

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

1. **Strategy in plain language** ("10-stock AI and semiconductor index, max 15% per stock, keep 10% cash, exclude Intel, conservative") → validated constraints: holdings, stock/sector caps, cash reserve, weighting, risk profile, include/exclude sectors, tickers and themes. Deterministic parser; OpenAI fills gaps when configured, re-validated against the same bounds.
2. **Index construction**: universe and contracts from the Coinbase Tokenized Stocks API; eligibility screen with a reason for every excluded token; momentum / quality / low-vol factor scores by risk profile; equal, inverse-volatility or score weighting with iterative stock and sector caps; validation report; risk (volatility, beta vs SPY, HHI); in-sample backtest vs SPY (labelled with its biases); per-holding forensic flags (distressed, falling knife, high volatility, deep drawdown).
3. **Portfolio**: read holdings from any Base address (read-only `balanceOf` across every tokenized-stock contract via JSON-RPC batch) or enter them manually; exposure, risk, drift vs the index, and a rebalancing plan. Connecting a browser wallet asks it to switch to Base (chain 8453). Each proposed trade is approved by the user, links to its token contract on BaseScan, and exports as CSV with contract addresses for execution with the user's tokenized-stock provider. Autopsy never signs or executes trades. Coinbase tokenized stocks are available only to eligible persons outside the US.

Code: `backend/stocks/` · UI: `frontend/src/app/stocks/page.tsx`.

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

## Deploy (Vercel only)

Two Vercel projects from this repo:

| Project | Root directory | Environment variables |
|---|---|---|
| `autopsy-api` | `backend` | `CMC_API_KEY`, `OPENAI_API_KEY`, `DATABASE_URL` (Postgres, e.g. Neon from the Vercel Marketplace), `CRON_SECRET` |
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
                                   └─ stocks/               Stock Autopsy (Base)
```

## Known limitations

- Market contagion and CMC DEX quotes need a CMC Pro key. `/v2/cryptocurrency/ohlcv/historical` is not included in the current plan (403), so the correlation matrix is shown as a labelled return-profile similarity and change-point detection uses quote windows.
- CMC DEX quotes cover the pools CMC indexes; other pools keep DexScreener figures and are labelled as such.
- Liquidity trends need stored history (≥3 snapshots over ≥12h); a fresh deployment starts empty.
- On-chain transaction counts are estimates (no explorer API yet) and are excluded from scoring.
- Sector tags for tokenized stocks are a static, Autopsy-maintained map; new listings default to "Other".
- The Stock Autopsy backtest is in-sample and illustrative.

## Team

**Joseph-hackathon** · [github.com/Joseph-hackathon](https://github.com/Joseph-hackathon)
