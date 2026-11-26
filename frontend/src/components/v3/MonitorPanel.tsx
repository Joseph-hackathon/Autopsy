"use client";

import { useCallback, useEffect, useState } from "react";
import { SectionHead, fmtTime } from "./ui";

export function useOwnerId() {
  const [owner, setOwner] = useState<string>("");
  useEffect(() => {
    let id = localStorage.getItem("autopsy_owner");
    if (!id) {
      id = (crypto.randomUUID?.() || `${Date.now()}${Math.random()}`).replace(/[^A-Za-z0-9]/g, "").slice(0, 32);
      localStorage.setItem("autopsy_owner", id);
    }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reading a browser-only value once on mount
    setOwner(id);
  }, []);
  return owner;
}

export async function addToWatchlist(owner: string, symbol: string, thresholds?: Record<string, number>) {
  const r = await fetch("/api/watchlist", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ owner, symbol, ...(thresholds || {}) }) });
  const d = await r.json().catch(() => null);
  if (!r.ok) throw new Error(d?.detail || "Could not add to watchlist");
  return d;
}

export default function MonitorPanel({ currentSymbol, history, onInvestigate }: { currentSymbol?: string; history?: any[]; onInvestigate?: (s: string) => void }) {
  const owner = useOwnerId();
  const [items, setItems] = useState<any[]>([]);
  const [events, setEvents] = useState<any[]>([]);
  const [symbol, setSymbol] = useState("");
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState("");
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState<Record<string, number>>({});

  const load = useCallback(async () => {
    if (!owner) return;
    const [w, e] = await Promise.all([
      fetch(`/api/watchlist?owner=${owner}`).then(r => r.ok ? r.json() : { items: [] }).catch(() => ({ items: [] })),
      fetch(`/api/monitor/events?owner=${owner}`).then(r => r.ok ? r.json() : { events: [] }).catch(() => ({ events: [] })),
    ]);
    setItems(w.items || []);
    setEvents(e.events || []);
  }, [owner]);

  // eslint-disable-next-line react-hooks/set-state-in-effect -- async fetch; state is set after the request resolves
  useEffect(() => { load(); }, [load]);

  const add = async (s: string) => {
    if (!s) return;
    setBusy("add"); setMsg("");
    try { await addToWatchlist(owner, s.toUpperCase()); setSymbol(""); await load(); } catch (e: any) { setMsg(e.message); }
    setBusy("");
  };
  const startEdit = (i: any) => { setEditing(i.cmc_id); setDraft({ liquidity_drop_pct: i.liquidity_drop_pct, volume_drop_pct: i.volume_drop_pct, price_drop_pct: i.price_drop_pct }); };
  const saveEdit = async (sym: string) => {
    setBusy("save"); setMsg("");
    try { await addToWatchlist(owner, sym, draft); setEditing(null); await load(); } catch (e: any) { setMsg(e.message); }
    setBusy("");
  };
  const remove = async (cmcId: number) => { await fetch(`/api/watchlist?owner=${owner}&cmc_id=${cmcId}`, { method: "DELETE" }); load(); };
  const runNow = async () => {
    setBusy("run"); setMsg("");
    const r = await fetch(`/api/monitor/run?owner=${owner}`, { method: "POST" }).catch(() => null);
    const d = r ? await r.json().catch(() => null) : null;
    setMsg(d ? `Collected fresh snapshots for ${d.assets_checked} asset${d.assets_checked === 1 ? "" : "s"}.` : "Snapshot run failed.");
    await load();
    setBusy("");
  };
  const watching = currentSymbol && items.some(i => i.symbol === currentSymbol);

  return (
    <div className="v3 grid grid-cols-1 lg:grid-cols-2 gap-6 fade-in">
      <section>
        <SectionHead eyebrow="Watchlist" title={items.length ? `${items.length} asset${items.length === 1 ? "" : "s"} under watch` : "Nothing watched yet"}
          sub="Watched assets are re-collected daily and compared with their previous snapshot."
          right={items.length > 0 && <button disabled={busy === "run"} onClick={runNow} className="btn btn-secondary">{busy === "run" ? "Collecting…" : "Collect now"}</button>} />
        {currentSymbol && !watching && <button onClick={() => add(currentSymbol)} disabled={busy === "add"} className="btn btn-primary mb-5">Watch {currentSymbol}</button>}
        <form onSubmit={e => { e.preventDefault(); add(symbol); }} className="flex gap-2 mb-4">
          <input value={symbol} onChange={e => setSymbol(e.target.value)} placeholder="Add a ticker" className="input uppercase" aria-label="Ticker to watch" />
          <button className="btn btn-secondary" disabled={busy === "add" || !symbol}>Add</button>
        </form>
        {msg && <p className="text-sm muted mb-3">{msg}</p>}
        {items.length > 0 && (
          <table className="table table-stack table-stack-plain">
            <tbody>{items.map(i => (
              <tr key={i.cmc_id}>
                <td><button className="link font-medium" onClick={() => onInvestigate?.(i.symbol)}>{i.symbol}</button></td>
                {editing === i.cmc_id ? (
                  <td className="text-xs" colSpan={1}>
                    <div className="flex flex-wrap items-center gap-2">
                      {([["liquidity_drop_pct", "Liquidity"], ["volume_drop_pct", "Volume"], ["price_drop_pct", "Price"]] as const).map(([k, l]) => (
                        <label key={k} className="flex items-center gap-1 text-[#888]">{l} −
                          <input type="number" min={1} max={100} value={draft[k] ?? ""} onChange={e => setDraft(d => ({ ...d, [k]: Number(e.target.value) }))}
                            className="input" style={{ width: 56, padding: "3px 6px", fontSize: 12 }} aria-label={`${l} drop threshold percent`} />%</label>
                      ))}
                    </div>
                  </td>
                ) : (
                  <td className="text-xs muted">alert on liquidity −{i.liquidity_drop_pct}%, volume −{i.volume_drop_pct}%, price −{i.price_drop_pct}%</td>
                )}
                <td className="r whitespace-nowrap">
                  {editing === i.cmc_id
                    ? <><button onClick={() => saveEdit(i.symbol)} disabled={busy === "save"} className="btn-ghost text-xs" style={{ color: "var(--color-winter-green)" }}>Save</button><button onClick={() => setEditing(null)} className="btn-ghost text-xs">Cancel</button></>
                    : <><button onClick={() => startEdit(i)} className="btn-ghost text-xs">Thresholds</button><button onClick={() => remove(i.cmc_id)} className="btn-ghost text-xs">Remove</button></>}
                </td>
              </tr>))}</tbody>
          </table>
        )}
      </section>

      <section>
        <SectionHead eyebrow="Alerts" title={events.length ? "Threshold crossings" : "No alerts yet"}
          sub={events.length ? undefined : "Alerts appear once a watched asset has two snapshots and one of them crosses a threshold."} />
        {events.length > 0 && (
          <ul className="space-y-5 max-h-[420px] overflow-y-auto pr-2">
            {events.map(e => (
              <li key={e.id} className="flex gap-4">
                <span className={`dot mt-2 ${e.severity === "HIGH" ? "bg-sev-high" : "bg-sev-mid"}`} />
                <div>
                  <div className="text-sm">{e.message}</div>
                  <div className="text-xs faint mt-0.5">{fmtTime(e.created_at)} · {e.source}</div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {history && history.length > 0 && (
        <section className="lg:col-span-2">
          <SectionHead eyebrow="Investigation history" title={`Past results for ${currentSymbol}`} />
          <table className="table table-stack">
            <thead><tr><th>When</th><th className="r">Score</th><th>Verdict</th><th>Failure type</th></tr></thead>
            <tbody>{history.map((h, i) => (
              <tr key={i}><td className="muted">{fmtTime(h.created_at)}</td><td className="r num" data-label="Score">{h.score}</td><td data-label="Verdict">{h.verdict}</td><td className="muted" data-label="Failure type">{h.failure_type}</td></tr>
            ))}</tbody>
          </table>
        </section>
      )}
    </div>
  );
}
