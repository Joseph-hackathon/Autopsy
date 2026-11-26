"use client";

import { Info, Note, SectionHead, STATUS_STYLE, StatusBadge } from "./ui";

const ENDPOINTS = [
  { ep: "/v1/cryptocurrency/map", use: "Identity, rank, contract address", added: false },
  { ep: "/v1/cryptocurrency/info", use: "Metadata and links", added: false },
  { ep: "/v2/cryptocurrency/quotes/latest", use: "Quotes; in 3.0 also BTC/ETH benchmarks, pairs, listing date", added: false },
  { ep: "/v1/global-metrics/quotes/latest", use: "Global market cap and dominance", added: true },
  { ep: "/v1/cryptocurrency/listings/latest", use: "Market breadth, sector peers, ecosystems", added: true },
  { ep: "/v2/cryptocurrency/ohlcv/historical", use: "Daily series for correlation and change points", added: true },
  { ep: "/v4/dex/pairs/quotes/latest", use: "Live liquidity, volume and trades for each DEX pool", added: true },
];

export default function MethodologyPanel({ result }: { result: any }) {
  const trace = result.api_trace || [];
  const organs = result.organs || {};

  return (
    <div className="v3 space-y-6 fade-in">
      <section>
        <SectionHead eyebrow="CoinMarketCap" title="Endpoints behind this investigation"
          sub={result.sources_status?.cmc_pro_key ? "Pro API key is configured." : "No Pro API key on the server. Quotes come from CoinMarketCap's public asset page; 3.0 endpoints are unavailable."} />
        <table className="table table-stack">
          <thead><tr><th>Endpoint</th><th>Used for</th><th>Since</th><th className="r">This run</th></tr></thead>
          <tbody>{ENDPOINTS.map(e => {
            const calls = trace.filter((c: any) => c.endpoint === e.ep);
            const ok = calls.some((c: any) => c.ok);
            return (
              <tr key={e.ep}>
                <td className="mono text-xs">{e.ep}</td>
                <td className="muted" data-label="Used for">{e.use}</td>
                <td data-label="Since">{e.added ? <span className="pill">New in 3.0</span> : <span className="text-xs faint">2.0</span>}</td>
                <td className="r text-xs" data-label="This run">{!calls.length ? <span className="faint">not called</span> : ok ? <span className="pos">200 OK</span> : <span className="muted" title={calls.map((c: any) => c.error).join("; ")}>{calls[0]?.error || "failed"}</span>}</td>
              </tr>);
          })}</tbody>
        </table>
      </section>

      <section>
        <SectionHead eyebrow="Scoring" title="How each organ was scored"
          sub={`${Math.round((result.data_coverage || 0) * 100)}% of the planned evidence was available (${String(result.confidence).toLowerCase()} confidence). Organs without data are excluded and the remaining weights rescaled.`} />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-x-12">
          {Object.entries(organs).map(([k, o]: [string, any]) => (
            <div key={k} className="py-4" style={{ borderTop: "1px solid var(--color-hairline)" }}>
              <div className="flex justify-between items-baseline">
                <span className="font-medium capitalize flex items-center gap-2">{k}<Info text={o.rule} label="Scoring rule" /></span>
                <span className="flex items-center gap-4"><StatusBadge status={o.status} /><span className="num font-medium w-8 text-right">{o.score ?? "—"}</span></span>
              </div>
            </div>
          ))}
        </div>
        <Note>{result.score_method?.total} {result.score_method?.interpretation}</Note>
      </section>

      <section>
        <SectionHead eyebrow="Trace" title={`Every upstream call (${trace.length})`} sub="Keys are never logged. Green dot marks an endpoint added in 3.0." />
        <div className="overflow-x-auto">
          <table className="table table-stack">
            <thead><tr><th>Time</th><th>Provider</th><th>Endpoint</th><th className="r">Status</th><th className="r">ms</th></tr></thead>
            <tbody>{trace.map((c: any, i: number) => (
              <tr key={i}>
                <td className="mono text-xs muted">{String(c.at).slice(11, 19)}</td>
                <td className="muted" data-label="Provider">{c.provider}</td>
                <td className="mono text-xs" data-label="Endpoint">{c.new_in_3_0 && <span className="dot bg-sev-low mr-2" />}{c.endpoint}</td>
                <td className="r text-xs" data-label="Status" title={c.error || ""}>{c.ok ? <span className="pos">{c.http_status ?? "ok"}</span> : <span className="muted">{c.http_status ?? "—"}</span>}</td>
                <td className="r mono text-xs faint" data-label="Time taken">{c.elapsed_ms != null ? `${c.elapsed_ms} ms` : "—"}</td>
              </tr>))}</tbody>
          </table>
        </div>
      </section>

      <section>
        <SectionHead eyebrow="Labels" title="What each data label means" />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-x-12 gap-y-3">
          {Object.entries(STATUS_STYLE).map(([k, v]) => <div key={k} className="flex items-center gap-4 text-sm"><span className="w-36"><StatusBadge status={k} /></span><span className="muted">{v.tip}</span></div>)}
        </div>
        <Note>Only live, on-chain, stored-history and curated values can move a score. On-chain transaction counts shown in the report are estimates from volume and are excluded.</Note>
      </section>
    </div>
  );
}
