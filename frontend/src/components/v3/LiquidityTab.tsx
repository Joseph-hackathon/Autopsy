"use client";

import { useEffect, useState } from "react";
import { Info, Legend, LineChart, Note, SectionHead, Stat, StatusBadge, Unavailable, fmtPct, fmtTime, fmtUsd, signClass } from "./ui";

export default function LiquidityTab({ result, onWatch }: { result: any; onWatch?: () => void }) {
  const l = result.liquidity || {};
  // phones show the three largest pools first; the rest are one tap away
  const [allPools, setAllPools] = useState(false);
  const [phonePools, setPhonePools] = useState(8);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the first page size depends on the screen
    if (window.matchMedia("(max-width: 599px)").matches) setPhonePools(3);
  }, []);
  const cur = l.current || {};
  const ch = l.changes || {};
  const drain = l.drain || {};
  const hist = (l.history || []).map((h: any) => ({ liq: h.liquidity_usd, vol: h.volume_24h_usd }));

  if (l.status !== "LIVE_DATA") return <Unavailable reason={l.reason} />;

  return (
    <div className="v3 fade-in">
      <section className="mb-14">
        <div className="stat-row gap-y-6">
          <Stat label="DEX liquidity" value={fmtUsd(cur.liquidity_usd)} sub={`${cur.pool_count} pools · ${l.source}`} />
          <Stat label="Of market cap" value={cur.liquidity_to_mcap_pct !== null ? `${cur.liquidity_to_mcap_pct}%` : "—"} tone={cur.liquidity_to_mcap_pct < 0.5 ? "bad" : undefined} />
          <Stat label="Largest pool holds" value={cur.top_pool_share_pct !== null ? `${cur.top_pool_share_pct}%` : "—"} sub={cur.concentration_label?.toLowerCase()} tone={cur.top_pool_share_pct >= 90 ? "bad" : undefined} />
          <Stat label="DEX volume 24h" value={fmtUsd(cur.volume_24h_usd)} sub={cur.sell_pressure_pct !== null ? `${cur.sell_pressure_pct}% of trades were sells` : undefined} />
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-x-12 gap-y-14">
        <section className="lg:col-span-2">
          <SectionHead eyebrow="Measured change" title="Against stored snapshots" />
          <table className="table">
            <tbody>
              <Change label="Liquidity, ~24h" c={ch.liquidity_24h} />
              <Change label="Liquidity, ~7d" c={ch.liquidity_7d} />
              <Change label="Volume, ~7d" c={ch.volume_7d} />
              <tr><td className="muted">Price-adjusted, 24h <span className="faint">(estimate)</span></td>
                <td className={`r num ${signClass(ch.price_adjusted_liquidity_24h?.change_pct)}`}>{ch.price_adjusted_liquidity_24h ? fmtPct(ch.price_adjusted_liquidity_24h.change_pct) : "—"}</td><td /></tr>
            </tbody>
          </table>
          {l.inferred_capital_withdrawal && <p className="text-sm mt-4"><span className="neg">Inferred: </span><span className="body">{l.inferred_capital_withdrawal.text}</span></p>}
          <Note>A falling pool is not proof of capital flight. Pool value also moves with price and liquidity-provider repositioning.</Note>
        </section>

        <section className="lg:col-span-3">
          <SectionHead eyebrow="Drain rate" title={drain.status === "HISTORICAL_DATA" ? `${fmtPct(drain.daily_change_pct, 2)} per day` : "Not enough history yet"}
            sub={drain.status === "HISTORICAL_DATA" ? `Fitted over ${drain.points} snapshots spanning ${drain.span_hours} hours.` : drain.reason} right={<StatusBadge status={drain.status} />} />
          {drain.scenarios && (
            <div className="grid grid-cols-2 gap-4">
              {(["conservative", "accelerated"] as const).map(k => (
                <div key={k} className="card">
                  <div className="caption flex items-center gap-2">{k}<Info text={drain.scenarios[k].assumption} /></div>
                  <div className="mt-4 text-2xl font-semibold num">{drain.scenarios[k].days_to_half} days</div>
                  <div className="text-xs muted">until half is gone</div>
                  <div className="mt-2 text-sm body num">{drain.scenarios[k].days_to_90pct_loss} days to lose 90%</div>
                </div>
              ))}
            </div>
          )}
          {drain.acceleration && <p className="text-sm body mt-4">Trend: <span className="text-white">{drain.acceleration.label.toLowerCase()}</span> ({fmtPct(drain.acceleration.older_half_daily_pct, 2)}/day → {fmtPct(drain.acceleration.newer_half_daily_pct, 2)}/day).</p>}
          {drain.status !== "HISTORICAL_DATA" && onWatch && <button onClick={onWatch} className="btn btn-secondary mt-2">Watch {result.token} to start collecting</button>}
          {drain.status === "HISTORICAL_DATA" && hist.length >= 3 && (
            <div className="mt-8">
              <Legend items={[["Liquidity", "var(--color-accent)"], ["24h volume", "var(--color-text-muted)"]]} />
              <LineChart series={hist} keys={["liq", "vol"]} colors={["var(--color-accent)", "var(--color-text-muted)"]} />
            </div>
          )}
          {drain.caveat && <Note>{drain.caveat}</Note>}
        </section>
      </div>

      <section className="mt-14">
        <SectionHead eyebrow="Pools" title={`${(l.pools || []).length} largest pools`} right={<span className="text-xs faint">collected {fmtTime(l.collected_at)}</span>} />
        <div className="overflow-x-auto">
          <table className="table table-stack">
            <thead><tr><th>Pair</th><th>Venue</th><th className="r">Liquidity</th><th className="r">Share</th><th className="r">Volume 24h</th><th className="r">Trades 24h</th></tr></thead>
            <tbody>{(l.pools || []).slice(0, allPools ? 8 : phonePools).map((p: any) => (
              <tr key={p.pair_address}>
                <td>{p.url ? <a className="link" href={p.url} target="_blank" rel="noopener noreferrer">{p.pair} ↗</a> : p.pair}</td>
                <td className="muted" data-label="Venue">{p.dex} · {p.network}</td>
                <td className="r num" data-label="Liquidity">{fmtUsd(p.liquidity_usd)}</td>
                <td className="r num muted" data-label="Share">{cur.liquidity_usd ? `${((100 * (p.liquidity_usd || 0)) / cur.liquidity_usd).toFixed(1)}%` : "—"}</td>
                <td className="r num" data-label="Volume 24h">{fmtUsd(p.volume_24h_usd)}</td><td className="r num muted" data-label="Trades 24h">{p.txns_24h ?? "—"}</td>
              </tr>))}</tbody>
          </table>
        </div>
        {!allPools && (l.pools || []).length > phonePools && (
          <button type="button" className="hm-btn-ghost st-more" onClick={() => setAllPools(true)}>Show all {Math.min(8, (l.pools || []).length)} pools</button>
        )}
                {l.note && <Note>{l.note}</Note>}
      </section>
    </div>
  );
}

function Change({ label, c }: { label: string; c: any }) {
  return (
    <tr><td className="muted">{label}</td>
      <td className={`r num ${c ? signClass(c.change_pct) : "faint"}`}>{c ? fmtPct(c.change_pct) : "no baseline yet"}</td>
      <td className="r text-xs faint">{c ? `since ${fmtTime(c.baseline_at)}` : ""}</td></tr>
  );
}
