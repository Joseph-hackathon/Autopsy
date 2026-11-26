"use client";

import { Note, SectionHead, Stat, StatusBadge, Unavailable, fmtPct, fmtTime, fmtUsd, signClass } from "./ui";

function corrBg(v: number | null) {
  if (v === null || v === undefined) return "transparent";
  const a = Math.min(1, Math.abs(v));
  return v >= 0 ? `rgba(20,241,149,${0.05 + a * 0.35})` : `rgba(249,112,102,${0.05 + a * 0.35})`;
}

export default function MarketContextTab({ result }: { result: any }) {
  const mc = result.market_context || {};
  if (mc.status !== "LIVE_DATA" && mc.status !== "HISTORICAL_DATA") {
    return <Unavailable reason={mc.reason || "Market context needs CoinMarketCap's global-metrics, listings and quotes endpoints. Add CMC_API_KEY to the API deployment."} />;
  }
  const g = mc.global || {};
  const glob = g.global || {};
  const stress = g.stress_index || {};
  const cls = mc.classification || {};
  const corr = mc.correlation || {};
  const rv = mc.relative_volume;
  const sym = result.token;

  return (
    <div className="v3 fade-in">
      {mc.status === "HISTORICAL_DATA" && (
        <p className="text-sm muted mb-8">CoinMarketCap is not responding. Showing the last stored market snapshot from {fmtTime(mc.stale_since)}.</p>
      )}

      {/* The answer */}
      <section className="mb-14">
        <div className="eyebrow">Is it the market, or the project?</div>
        <h2 className="h2 mt-3">{cls.label ? cls.label.charAt(0) + cls.label.slice(1).toLowerCase() : "Undetermined"}</h2>
        <p className="lead mt-3 max-w-3xl">{cls.explanation || cls.reason}</p>
        {cls.market_explained_share_pct !== null && cls.market_explained_share_pct !== undefined && (
          <div className="mt-6 max-w-xl">
            <div className="flex flex-wrap justify-between gap-x-4 gap-y-1 text-xs muted mb-2">
              <span>Shared with the market · {cls.market_explained_share_pct}%</span>
              <span>Beyond the market · {(100 - cls.market_explained_share_pct).toFixed(1)}%</span>
            </div>
            <div className="bar" style={{ height: 6, background: "var(--color-destructive-wash)" }}>
              <span style={{ width: `${cls.market_explained_share_pct}%`, background: "var(--color-text-secondary)" }} />
            </div>
          </div>
        )}
        <div className="mt-4 flex gap-4 text-xs"><StatusBadge status={cls.status} /><span className="faint">Relationship: {cls.relationship} · {cls.window} window</span></div>
      </section>


      {/* 2. The asset against its benchmarks and peers */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-12 gap-y-14">
        <section>
          <SectionHead eyebrow="Relative performance" title={`${sym} against its benchmarks`} />
          <table className="table table-stack">
            <thead><tr><th>Window</th><th className="r">{sym}</th>{mc.benchmarks?.map((b: any) => <th key={b.symbol} className="r">vs {b.symbol === "TOP-200 MEDIAN" ? "market" : b.symbol}</th>)}{mc.sector && <th className="r">vs sector</th>}</tr></thead>
            <tbody>
              {mc.relative_performance?.map((r: any) => (
                <tr key={r.window}>
                  <td className="muted">{r.window}</td>
                  <td className={`r num ${signClass(r.asset)}`} data-label={sym}>{fmtPct(r.asset)}</td>
                  {mc.benchmarks?.map((b: any) => { const v = r[`vs_${b.symbol}`]; return <td key={b.symbol} data-label={`vs ${b.symbol === "TOP-200 MEDIAN" ? "market" : b.symbol}`} className={`r num ${signClass(v)}`}>{v === undefined ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(1)}`}</td>; })}
                  {mc.sector && <td data-label="vs sector" className={`r num ${signClass(r.vs_SECTOR)}`}>{r.vs_SECTOR === undefined ? "—" : `${r.vs_SECTOR > 0 ? "+" : ""}${r.vs_SECTOR.toFixed(1)}`}</td>}
                </tr>
              ))}
            </tbody>
          </table>
          <Note>Differences are in percentage points. Percent changes are point to point, not drawdowns from peak.</Note>
          {rv && (
            <div className="mt-8">
              <div className="label">24h volume vs market</div>
              <div className="flex items-baseline gap-3 mt-1">
                <span className={`text-xl font-semibold num ${signClass(rv.relative_pts)}`}>{rv.relative_pts > 0 ? "+" : ""}{rv.relative_pts} pts</span>
                <span className="text-sm muted">{rv.label.toLowerCase()}</span>
              </div>
              <p className="text-xs faint mt-1">{sym} {fmtPct(rv.asset_volume_change_24h)} · market median {fmtPct(rv.market_median_volume_change_24h)}</p>
            </div>
          )}
        </section>

        <section>
          <SectionHead eyebrow="Sector peers" title={mc.sector ? mc.sector.tag.replace(/-/g, " ") : "No peer group"} sub={mc.sector ? `${mc.sector.peer_count} assets in the top 200 share this tag` : "No tag on this asset is shared by at least three top-200 assets."} />
          {mc.sector && (
            <table className="table">
              <tbody>
                <tr><td className="font-medium">Peer median</td><td className={`r num ${signClass(mc.sector.median_30d)}`}>{fmtPct(mc.sector.median_30d)}</td></tr>
                {mc.sector.peers.slice(0, 6).map((p: any) => (
                  <tr key={p.id}><td className="muted">{p.symbol}</td><td className={`r num ${signClass(p["30d"])}`}>{fmtPct(p["30d"])}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>

      {/* 3. The wider market */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-12 gap-y-14">
        <section>
          <SectionHead eyebrow="Market today" />
          <div className="stat-row gap-y-6">
            <Stat label="Stress index" value={stress.value ?? "—"} sub={stress.label?.toLowerCase()} tone={stress.value >= 70 ? "bad" : undefined} />
            <Stat label="Total market cap" value={fmtUsd(glob.total_market_cap)} sub={`${fmtPct(glob.market_cap_change_24h_pct, 2)} in 24h`} />
            <Stat label="BTC dominance" value={glob.btc_dominance ? `${glob.btc_dominance.toFixed(1)}%` : "—"} />
            <Stat label="Top 200 down 20%+ (30d)" value={g.breadth?.["30d"] ? `${g.breadth["30d"].share_down_pct}%` : "—"} sub={g.breadth?.["30d"] ? `median ${fmtPct(g.breadth["30d"].median_change_pct)}` : undefined} />
          </div>
        </section>
        {g.ecosystems?.length > 0 && (
          <section>
            <SectionHead eyebrow="Ecosystem stress" title="Weakest sectors this month" />
            <EcosystemList items={g.ecosystems.slice(0, 7)} highlight={mc.sector?.tag} />
          </section>
        )}
      </div>

      {/* 4. Co-movement (advanced) */}
      <section>
          <SectionHead eyebrow={corr.type === "daily_log_return_pearson" ? "Correlation · 90 days" : "Return similarity"} title="How it moves with others" />
          {corr.symbols?.length >= 2 ? (
            <>
              <div className="overflow-x-auto">
                <table className="text-xs num">
                  <thead><tr><th />{corr.symbols.map((s: string) => <th key={s} className="px-3 pb-2 font-medium muted">{s}</th>)}</tr></thead>
                  <tbody>{corr.matrix.map((row: any[], i: number) => (
                    <tr key={i}><td className="pr-3 muted">{corr.symbols[i]}</td>
                      {row.map((v, j) => <td key={j} className="px-3 py-2 text-center rounded" style={{ background: corrBg(v) }}>{v === null ? "—" : v.toFixed(2)}</td>)}</tr>
                  ))}</tbody>
                </table>
              </div>
              <Note>{corr.reason ? `${corr.reason} ` : ""}{corr.note}</Note>
            </>
          ) : <p className="body text-sm">{corr.reason || "Not enough data to compare."}</p>}
      </section>

      <Note>{mc.method?.classification}</Note>
    </div>
  );
}

export function EcosystemList({ items, highlight }: { items: any[]; highlight?: string }) {
  const worst = Math.min(...items.map(e => e.median_30d), -1);
  return (
    <div className="space-y-3">
      {items.map(e => (
        <div key={e.tag}>
          <div className="flex justify-between text-sm">
            <span className={e.tag === highlight ? "" : "body"} style={e.tag === highlight ? { color: "var(--color-accent)" } : undefined}>{e.tag.replace(/-/g, " ")}</span>
            <span className={`num ${signClass(e.median_30d)}`}>{fmtPct(e.median_30d)}</span>
          </div>
          <div className="bar mt-1.5"><span className={e.median_30d < 0 ? "bg-sev-high" : ""} style={{ width: `${Math.min(100, (Math.abs(e.median_30d) / Math.abs(worst)) * 100)}%` }} /></div>
        </div>
      ))}
    </div>
  );
}
