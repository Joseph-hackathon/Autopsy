# CoinMarketCap integration: requests, responses, transformations

All calls go through `backend/cmc_pro.py` (3.0 endpoints) or `backend/cmc_api.py` (2.0 baseline), send the key as the `X-CMC_PRO_API_KEY` header, and are recorded in the investigation's `api_trace` (shown in the Methodology tab). Responses below are trimmed to the fields Autopsy reads.

## New in 3.0

### `GET /v1/global-metrics/quotes/latest?convert=USD`
Feature: Global Market Contagion (stress index, landing-page market strip). Cached 5 min.

```json
{ "data": { "btc_dominance": 55.1, "eth_dominance": 12.0, "active_cryptocurrencies": 9876,
  "quote": { "USD": { "total_market_cap": 3.1e12, "total_volume_24h": 9.0e10,
    "total_market_cap_yesterday_percentage_change": -1.2 } } } }
```
Transformation: `-10 × total_market_cap_yesterday_percentage_change` (clipped 0–100) is one of three stress-index components (weight 0.3). Stored as a global snapshot; when the endpoint later fails, the last snapshot is served marked `HISTORICAL_DATA` with `stale_since`.

### `GET /v1/cryptocurrency/listings/latest?limit=200&aux=tags,platform,cmc_rank,num_market_pairs,date_added`
Feature: market breadth, sector peers, ecosystem stress overview, relative volume. Cached 10 min.

```json
{ "data": [ { "id": 26998, "symbol": "SCR", "tags": [ { "slug": "layer-2" }, { "slug": "zero-knowledge-proofs" } ],
  "quote": { "USD": { "percent_change_7d": -11.2, "percent_change_30d": -38.5, "percent_change_90d": -61.0,
    "volume_change_24h": -22.4 } } } ] }
```
Transformations (stablecoins removed):
- Breadth: share of assets down ≥10% / ≥20% / ≥30% over 7d / 30d / 90d, plus the median change → stress index (weights 0.4 and 0.3).
- Sector: the most specific asset tag shared by ≥3 top-200 assets → peer median per window.
- Ecosystems: every tag shared by ≥5 assets → median 30d change, worst first.
- Relative volume: asset `volume_change_24h` − market median `volume_change_24h`.

### `GET /v2/cryptocurrency/ohlcv/historical?id={id}&time_start=YYYY-MM-DD&time_end=YYYY-MM-DD&interval=daily`
Feature: correlation matrix (asset, BTC, ETH, up to 3 peers) and AIF-01 change-point detection. Plan-dependent; when unavailable the UI states it and shows a labelled return-profile similarity instead.

```json
{ "data": { "1": { "quotes": [ { "time_open": "2026-09-01T00:00:00.000Z",
  "quote": { "USD": { "close": 61234.5, "volume": 3.2e10, "market_cap": 1.2e12 } } } ] } } }
```
Transformation: daily log returns → Pearson correlation on common dates; CUSUM mean-shift over 90 days.

### `GET /v4/dex/pairs/quotes/latest?network_slug={network}&contract_address={pool1,pool2,…}&skip_invalid=true`
Feature: Liquidity Death & Capital Flight Tracking. Pools are first discovered by token contract (DexScreener `/latest/dex/tokens/{address}`), then quoted by CMC for those exact pool contracts, up to 25 per network. CMC figures replace DexScreener's wherever CMC indexes the pool; each pool records its source. Cached 2 min.

```json
{ "data": [ { "contract_address": "0xA43f…", "dex_slug": "uniswap-v3", "network_slug": "ethereum",
  "base_asset_symbol": "PEPE", "quote_asset_symbol": "WETH", "num_transactions_24h": 774,
  "quote": [ { "liquidity": 22500000, "volume_24h": 1660000, "price": 0.0000035, "percent_change_price_24h": 3.4 } ] } ] }
```
Transformation: pools stored as timestamped snapshots → total liquidity, liquidity/market cap, HHI concentration, changes vs stored baselines, least-squares drain rate, acceleration (older vs newer half), conservative/accelerated exhaustion scenarios.

Note: `/v4/dex/spot-pairs/latest` requires a `dex_id`/`dex_slug` per call, so it cannot list every pool for a token in one request; the pair-quotes endpoint is used instead.

## Existing (2.0) endpoints, extended use in 3.0

### `GET /v2/cryptocurrency/quotes/latest?id={asset},1,1027&aux=tags,num_market_pairs,date_added,platform`
2.0 fetched the asset only. 3.0 fetches the asset plus BTC (1) and ETH (1027) in one call for relative performance, and reads `num_market_pairs` (Access organ) and `date_added` (Development organ).

### `GET /v1/cryptocurrency/map?symbol={SYMBOL}` · `GET /v1/cryptocurrency/info?id={id}`
Identity resolution by lowest CMC rank, contract address and platform (used to pick the DEX network and the GoPlus chain), metadata and links.

## Failure handling

| Situation | Behaviour |
|---|---|
| No `CMC_API_KEY` | 3.0 endpoints report `DATA_UNAVAILABLE`; quotes come from CoinMarketCap's public asset page and are labelled as such |
| 401 / 403 / plan restriction | Recorded in `api_trace` with CMC's `error_message`; dependent output marked unavailable |
| Endpoint down after a previous success | Last stored global snapshot served as `HISTORICAL_DATA` with `stale_since` |
| Any failure | No synthetic value is substituted into a score |
