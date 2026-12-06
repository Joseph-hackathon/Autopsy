"use client";

import { useEffect, useMemo, useState } from "react";
import BackgroundEffects from "@/components/BackgroundEffects";
import { LineChart, SiteFooter, SiteHeader, fmtPct, fmtTime, fmtUsd } from "@/components/v3/ui";
import { CountUp, Glide } from "@/components/home/Motion";
import AmbientLight from "@/components/AmbientLight";
import BottomIsland, { Icons } from "@/components/BottomIsland";

const EXAMPLES = [
  "A 10-stock AI and semiconductor index, max 15% per stock, keep 10% cash, exclude Intel, conservative",
  "Equal weight healthcare and consumer staples, no tobacco, 8 stocks",
  "Aggressive growth, 12 names, avoid crypto and EVs, include Apple, max 30% per sector",
];
const EXAMPLE_LABELS = ["AI & semiconductors", "Defensive staples", "Aggressive growth"];

async function post(url: string, body: any) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await r.json().catch(() => null);
  if (!r.ok) throw new Error(d?.detail || `Request failed (${r.status})`);
  return d;
}

function parseHoldings(text: string): Record<string, number> {
  const out: Record<string, number> = {};
  for (const m of text.matchAll(/([A-Za-z.]{1,8})\s*[:=]?\s*([\d.]+)/g)) out[m[1].toUpperCase()] = (out[m[1].toUpperCase()] || 0) + parseFloat(m[2]);
  return out;
}

const sentence = (s: string) => { const t = String(s || "").replace(/_/g, " ").toLowerCase(); return t.charAt(0).toUpperCase() + t.slice(1); };
const Pct = ({ v }: { v?: number | null }) => <span className="st-delta" data-up={v != null && v >= 0}>{fmtPct(v)}</span>;
/** Depth of a stock token's DEX pools on Base, from BaseStonk's pair registry. */
function PoolTag({ m }: { m: any }) {
  if (!m?.available) return null;
  return <span className="st-pool" data-depth={m.depth} title={m.has_dex_market ? "DEX liquidity on Base (BaseStonk)" : "No DEX pool on Base yet (BaseStonk)"}>
    {m.has_dex_market ? `${fmtUsd(m.liquidity_usd)} pool` : "No pool"}</span>;
}
const Chevron = () => <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>;

export default function StockAutopsy() {
  const [universe, setUniverse] = useState<any>(null);
  const [instructions, setInstructions] = useState(EXAMPLES[0]);
  const [rules, setRules] = useState<any>(null);
  const [showRules, setShowRules] = useState(false);
  const [view, setView] = useState<"strategy" | "index" | "portfolio">("strategy");
  // phones get the same facts in a shorter order: top holdings first, checks folded, the rest a tap away
  const [phone, setPhone] = useState(false);
  const [allHoldings, setAllHoldings] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 599px)");
    const on = () => setPhone(mq.matches);
    on(); mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  const [index, setIndex] = useState<any>(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const [source, setSource] = useState<"wallet" | "manual">("wallet");
  const [address, setAddress] = useState("");
  const [manual, setManual] = useState("NVDA 4, MSFT 2, KO 15");
  const [cash, setCash] = useState(250);
  const [pf, setPf] = useState<any>(null);
  const [approved, setApproved] = useState<Record<string, boolean>>({});
  const [copied, setCopied] = useState("");
  const [research, setResearch] = useState<any>(null);
  const [researchFor, setResearchFor] = useState<string>("");

  useEffect(() => {
    fetch("/api/stocks/universe").then(r => (r.ok ? r.json() : null)).then(setUniverse).catch(() => null);
    const saved = localStorage.getItem("stock_autopsy_index");
    // eslint-disable-next-line react-hooks/set-state-in-effect -- restoring a saved index from browser storage on mount
    if (saved) try { const s = JSON.parse(saved); setIndex(s); setRules(s.constraints); } catch { /* ignore */ }
  }, []);

  const live = useMemo(() => (universe?.tokens || []).filter((t: any) => t.total_supply > 0), [universe]);
  const go = (id: string) => setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
  // each step has its own address (?step=index), so Back / Forward move between steps
  const open = (v: "strategy" | "index" | "portfolio") => {
    const url = v === "strategy" ? "/stocks" : `/stocks?step=${v}`;
    if (window.location.pathname + window.location.search !== url) window.history.pushState({ step: v }, "", url);
    setView(v); window.scrollTo({ top: 0, behavior: "smooth" });
  };
  useEffect(() => {
    const read = () => {
      const st = new URLSearchParams(window.location.search).get("step");
      return st === "index" || st === "portfolio" ? st : "strategy";
    };
    // eslint-disable-next-line react-hooks/set-state-in-effect -- a reload or shared link opens its step
    setView(read());
    const onPop = () => { setView(read()); window.scrollTo({ top: 0 }); };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const readRules = async () => {
    if (showRules && rules) { setShowRules(false); return; }
    setBusy("parse"); setErr("");
    try { setRules(await post("/api/stocks/strategy/parse", { instructions })); setShowRules(true); } catch (e: any) { setErr(e.message); }
    setBusy("");
  };
  const build = async (useRules: boolean) => {
    setBusy("build"); setErr("");
    try {
      const d = await post("/api/stocks/index/build", useRules && rules ? { constraints: rules } : { instructions });
      setIndex(d); setRules(d.constraints); setPf(null); setShowRules(false);
      localStorage.setItem("stock_autopsy_index", JSON.stringify(d));
      open("index");
    } catch (e: any) { setErr(e.message); }
    setBusy("");
  };
  const openResearch = async (ticker: string) => {
    setResearchFor(ticker); setResearch(null);
    const r = await fetch(`/api/stocks/research/${ticker}`).then(x => (x.ok ? x.json() : null)).catch(() => null);
    setResearch(r || { error: true });
  };
  const connect = async () => {
    const eth = (window as any).ethereum;
    if (!eth) { setErr("No browser wallet found. Paste a Base address instead."); return; }
    try {
      const [acct] = await eth.request({ method: "eth_requestAccounts" });
      setAddress(acct); setSource("wallet"); setErr("");
      // ask the wallet to use Base (8453); the user approves the switch in their wallet. Reading balances works either way.
      try { await eth.request({ method: "wallet_switchEthereumChain", params: [{ chainId: "0x2105" }] }); }
      catch (sw: any) {
        if (sw?.code === 4902) {
          await eth.request({ method: "wallet_addEthereumChain", params: [{ chainId: "0x2105", chainName: "Base", nativeCurrency: { name: "Ether", symbol: "ETH", decimals: 18 },
            rpcUrls: ["https://mainnet.base.org"], blockExplorerUrls: ["https://basescan.org"] }] }).catch(() => {});
        }
      }
    } catch (e: any) { setErr(e?.message || "Wallet connection was declined."); }
  };
  const analyze = async () => {
    const useWallet = source === "wallet";
    setBusy("pf"); setErr(""); setApproved({});
    try {
      setPf(await post("/api/stocks/portfolio", {
        address: useWallet ? address : undefined, holdings: useWallet ? undefined : parseHoldings(manual),
        cash_usd: Number(cash) || 0, target: index ? { holdings: index.holdings, cash_pct: index.cash_pct } : undefined,
      }));
      go("portfolio-result");
    } catch (e: any) { setErr(e.message); }
    setBusy("");
  };
  const exportApproved = () => {
    const rows = (pf?.rebalance_plan || []).filter((t: any) => approved[t.ticker]);
    const tokens: Record<string, any> = Object.fromEntries(live.map((t: any) => [t.ticker, t]));
    const csv = ["action,token,contract_address,units,usd,current_pct,target_pct,base_dex_liquidity_usd,share_of_pool_pct,bankr_instruction",
      ...rows.map((t: any) => [t.action, tokens[t.ticker]?.symbol || t.ticker, tokens[t.ticker]?.contract_address || "", t.units, t.usd, t.current_pct, t.target_pct,
        t.base_market?.liquidity_usd ?? "", t.pool_share_pct ?? "", t.bankr_prompt ? `"${t.bankr_prompt}"` : ""].join(","))].join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "approved-rebalance-plan.csv";
    a.click();
  };
  const exportIndex = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(index, null, 2)], { type: "application/json" }));
    a.download = "stock-autopsy-index.json";
    a.click();
  };
  const set = (k: string, v: any) => setRules((c: any) => ({ ...c, [k]: v }));
  const cycleSector = (s: string) => setRules((c: any) => {
    const inc = c.include_sectors.includes(s), exc = c.exclude_sectors.includes(s);
    return { ...c, include_sectors: inc ? c.include_sectors.filter((x: string) => x !== s) : exc ? c.include_sectors : [...c.include_sectors, s],
      exclude_sectors: inc ? [...c.exclude_sectors, s] : c.exclude_sectors.filter((x: string) => x !== s) };
  });
  const approvedCount = Object.values(approved).filter(Boolean).length;
  const bankrLines = (pf?.rebalance_plan || []).filter((t: any) => approved[t.ticker] && t.bankr_prompt).map((t: any) => t.bankr_prompt as string);
  const copyBankr = async () => {
    try { await navigator.clipboard.writeText(bankrLines.join("\n")); setCopied(`Copied ${bankrLines.length} Bankr instruction${bankrLines.length === 1 ? "" : "s"}`); }
    catch { setCopied("Copy blocked by the browser. Select the instructions below instead."); }
    window.setTimeout(() => setCopied(""), 3200);
  };
  const contractOf = (ticker: string) => (universe?.tokens || []).find((x: any) => x.ticker === ticker)?.contract_address as string | undefined;
  const steps: { k: "strategy" | "index" | "portfolio"; label: string; done: boolean; ready: boolean }[] = [
    { k: "strategy", label: "Strategy", done: !!index, ready: true },
    { k: "index", label: "Index", done: !!index, ready: !!index },
    { k: "portfolio", label: "My portfolio", done: !!pf && !pf.empty, ready: true },
  ];

  return (
    <div className="has-island min-h-screen bg-transparent overflow-x-clip relative flex flex-col">
      <BackgroundEffects />
      {/* the same soft light and grain as the opening band on the crypto page */}
      <div className="page-light" aria-hidden="true">
        <AmbientLight />
        <div className="page-light-fade" />
      </div>
      <SiteHeader active="stocks" right={
        <div className="st-head-right">
          <span className="st-live" data-ready={live.length > 0} title={live.length ? `${live.length} tokenized stocks live on Base` : undefined}>
            <svg className="st-base-mark" width="15" height="15" viewBox="0 0 111 111" aria-hidden="true"><path d="M54.921 110.034C85.359 110.034 110.034 85.402 110.034 55.017C110.034 24.6319 85.359 0 54.921 0C26.0432 0 2.35281 22.1714 0 50.3923H72.8467V59.6416H0C2.35281 87.8625 26.0432 110.034 54.921 110.034Z" /></svg>
            {live.length > 0 ? live.length : "—"} on Base
          </span>
          <button type="button" className="st-wallet" data-on={!!address} onClick={address ? () => open("portfolio") : connect}
            aria-label={address ? `Wallet ${address.slice(0, 6)}…${address.slice(-4)}, open portfolio` : "Connect a Base wallet"}>
            <svg className="st-base-mark" width="16" height="16" viewBox="0 0 111 111" aria-hidden="true"><path d="M54.921 110.034C85.359 110.034 110.034 85.402 110.034 55.017C110.034 24.6319 85.359 0 54.921 0C26.0432 0 2.35281 22.1714 0 50.3923H72.8467V59.6416H0C2.35281 87.8625 26.0432 110.034 54.921 110.034Z" /></svg>
            {address ? <><i className="st-wallet-dot" aria-hidden="true" /><span className="st-wallet-text">{`${address.slice(0, 6)}…${address.slice(-4)}`}</span></>
              : <span className="st-wallet-text">Connect wallet</span>}
          </button>
        </div>} />

      <main className="hm st flex-1 w-full max-w-[1180px] mx-auto px-4 md:px-6 relative z-10">
        {/* Steps: one view at a time */}
        <section id="strategy" className="st-intro" data-compact={view !== "strategy"} data-view={view}>
          {(view === "strategy" || (view === "index" && !index)) && (
            <>
              <h1 className="st-title">Build your index.<br />Understand your risk.<br />Manage your portfolio.</h1>
              <p className="st-sub">Tokenized stocks on Base</p>
            </>
          )}
          <div className="hm-tabs st-stepper-nav" role="tablist" aria-label="Steps">
            <Glide />
            {steps.map((st, i) => (
              <button key={st.k} type="button" role="tab" className="hm-tab" aria-selected={view === st.k} disabled={!st.ready} onClick={() => open(st.k)}>
                <span className="st-step-n" data-done={st.done}>{st.done ? "✓" : i + 1}</span>{st.label}
              </button>
            ))}
          </div>

          {(view === "strategy" || (view === "index" && !index)) && (
          <div className="st-composer hm-card">
            <label className="st-composer-label" htmlFor="strategy-input">Describe your index</label>
            <textarea id="strategy-input" value={instructions} onChange={e => setInstructions(e.target.value)} rows={3} className="st-textarea" spellCheck={false} />
            <div className="st-examples">
              {EXAMPLES.map((x, i) => (
                <button key={x} type="button" className="hm-chip" aria-pressed={instructions === x} data-on={instructions === x} onClick={() => setInstructions(x)}>{EXAMPLE_LABELS[i]}</button>
              ))}
            </div>

            {showRules && rules && (
              <div className="st-rules">
                <div className="st-rules-grid">
                  <Stepper label="Stocks" v={rules.holdings} min={3} max={30} on={v => set("holdings", v)} />
                  <Stepper label="Max per stock" unit="%" v={rules.max_weight_pct} min={1} max={100} on={v => set("max_weight_pct", v)} />
                  <Stepper label="Max per sector" unit="%" v={rules.max_sector_pct} min={5} max={100} step={5} on={v => set("max_sector_pct", v)} />
                  <Stepper label="Cash" unit="%" v={rules.cash_reserve_pct} min={0} max={50} on={v => set("cash_reserve_pct", v)} />
                </div>
                <Segmented label="Weighting" v={rules.weighting} opts={["inverse_volatility", "equal", "score"]} names={{ inverse_volatility: "Lower volatility", equal: "Equal", score: "By score" }} on={v => set("weighting", v)} />
                <Segmented label="Risk" v={rules.risk_profile} opts={["conservative", "balanced", "aggressive"]} on={v => set("risk_profile", v)} />
                <Segmented label="On-chain market" v={rules.require_base_market ? "dex" : "any"} opts={["any", "dex"]}
                  names={{ any: "Any Base token", dex: "Has a Base DEX pool" }} on={v => set("require_base_market", v === "dex")} />
                <div className="st-field">
                  <span className="st-field-label">Sectors <em>tap to include, again to exclude</em></span>
                  <div className="st-chips">
                    {(universe?.sectors || []).map((s: string) => {
                      const state = rules.include_sectors.includes(s) ? "in" : rules.exclude_sectors.includes(s) ? "out" : "";
                      return <button key={s} type="button" className="st-sector" data-state={state} onClick={() => cycleSector(s)}>{state === "in" ? "+ " : state === "out" ? "− " : ""}{s}</button>;
                    })}
                  </div>
                </div>
                {(rules.include_tickers.length > 0 || rules.exclude_tickers.length > 0 || rules.themes?.length > 0) && (
                  <div className="st-tags">
                    {rules.themes?.map((t: string) => <span key={t} className="st-tag">{t}</span>)}
                    {rules.include_tickers.map((t: string) => <span key={t} className="st-tag" data-state="in">Include {t}</span>)}
                    {rules.exclude_tickers.map((t: string) => <span key={t} className="st-tag" data-state="out">Exclude {t}</span>)}
                  </div>
                )}
              </div>
            )}

            <div className="st-composer-actions">
              <button type="button" className="hm-btn st-primary" disabled={!!busy || !instructions.trim()} onClick={() => build(showRules)}>
                {busy === "build" ? <><span className="hdr-spin" aria-hidden="true" />Building</> : showRules ? "Build with these rules" : "Build index"}
              </button>
              <button type="button" className="st-text-btn" disabled={!!busy} onClick={readRules}>
                {busy === "parse" ? "Reading…" : showRules ? "Hide rules" : "Adjust rules"}
              </button>
            </div>
            {err && <p className="st-error" role="alert">{err}</p>}
          </div>

          )}
        </section>

        {/* Index */}
        {view === "index" && index && (
          <section id="index" className="st-section">
            <header className="st-head">
              <div>
                <span className="rv-label">Your index</span>
                <h2 className="st-h2">{index.holdings.length} stocks from {index.eligible_count} eligible</h2>
              </div>
              <button type="button" className="hm-btn-ghost" onClick={exportIndex}>Export</button>
            </header>

            <div className="hm-stats st-stats5">
              <Fig label="Cash" value={`${index.cash_pct}%`} />
              <Fig label="Volatility · 1y" value={index.risk.volatility_pct ? `${index.risk.volatility_pct}%` : "—"} />
              <Fig label="Beta vs S&P 500" value={index.risk.beta_vs_spy ?? "—"} />
              <Fig label="Effective holdings" value={index.risk.effective_holdings} />
              <Fig label="Past year" value={index.backtest.available ? <Pct v={index.backtest.return_pct} /> : "—"} hint={index.backtest.available ? <>S&amp;P 500 {fmtPct(index.backtest.spy_return_pct)}</> : undefined} />
            </div>

            <div className="st-split">
              <div className="hm-card st-list">
                <div className="hm-row st-row hm-head" aria-hidden="true"><span>Stock</span><span>Weight</span><span className="hm-hide-sm">1y</span><span className="hm-hide-md">Watch for</span><span /></div>
                {index.holdings.slice(0, phone && !allHoldings ? 5 : undefined).map((h: any, i: number) => (
                  <button key={h.ticker} type="button" className="hm-row st-row" style={{ ["--i" as any]: i }} onClick={() => openResearch(h.ticker)}>
                    <span className="hm-asset">
                      {h.icon_url ? <img src={h.icon_url} alt="" width={36} height={36} loading="lazy" draggable={false} className="st-icon" /> : <span className="st-icon" />}
                      <span className="hm-asset-text">
                        <span className="hm-asset-name">{h.ticker}<em>{h.forced ? "required" : ""}</em></span>
                        <span className="st-row-sub"><PoolTag m={h.base_market} />{h.name} · {h.sector}</span>
                      </span>
                    </span>
                    <span className="st-weight"><span className="st-weight-track"><i style={{ width: `${Math.min(100, h.weight_pct * 4)}%` }} /></span><b>{h.weight_pct}%</b></span>
                    <span className="hm-hide-sm"><Pct v={h.stats.ret_1y} /></span>
                    <span className="hm-meta hm-hide-md">{h.flags.length ? h.flags.map((f: any) => sentence(f.flag)).join(" · ") : "—"}</span>
                    <span className="hm-go"><span className="hm-go-label">Research</span><Chevron /></span>
                  </button>
                ))}
                {phone && !allHoldings && index.holdings.length > 5 && (
                  <div className="hm-foot"><span>Top 5 of {index.holdings.length}</span>
                    <button type="button" className="hm-btn-ghost" onClick={() => setAllHoldings(true)}>Show all {index.holdings.length}</button></div>
                )}
              </div>

              <aside className="st-side">
                <details className="hm-card rv-panel st-checks-panel" open={!phone}>
                  <summary className="rv-panel-head"><span className="rv-label">Checks</span><span className="rv-hint">{index.validation.filter((c: any) => !c.info && c.pass).length}/{index.validation.filter((c: any) => !c.info).length} pass<Chevron /></span></summary>
                  <ul className="st-checks">
                    {index.validation.map((c: any, i: number) => (
                      <li key={c.check} data-pass={c.info ? "info" : c.pass} style={{ ["--i" as any]: i }}>
                        <i aria-label={c.info ? "information" : c.pass ? "pass" : "fail"}>{c.info ? "i" : c.pass ? "✓" : "✕"}</i><div><b>{c.check}</b><span>{c.detail}</span></div></li>
                    ))}
                  </ul>
                </details>
                <div className="hm-card rv-panel">
                  <div className="rv-panel-head"><span className="rv-label">Sectors</span></div>
                  <ul className="st-sectors">
                    {Object.entries(index.sector_exposure).map(([s, w]: [string, any], i: number) => (
                      <li key={s} style={{ ["--i" as any]: i }}><span>{s}</span><span className="st-sector-track"><i style={{ width: `${w}%` }} /></span><b>{w}%</b></li>
                    ))}
                  </ul>
                </div>
              </aside>
            </div>

            {index.backtest.available && (
              <div className="hm-card rv-panel st-chart">
                <div className="rv-panel-head">
                  <span className="rv-label">Past year · rebased to 100</span>
                  <span className="st-legend"><span><i style={{ background: "#c4dea8" }} />Your index</span><span><i style={{ background: "#8a8f80" }} />S&amp;P 500</span></span>
                </div>
                <LineChart series={index.backtest.series} keys={["index", "spy"]} colors={["#c4dea8", "#8a8f80"]} names={["Index", "S&P 500"]} height={220} />
                <p className="st-fine">{index.backtest.caveat}</p>
              </div>
            )}

            <details className="hm-card st-details">
              <summary><span>Not included <em>{index.ineligible.length}</em></span><Chevron /></summary>
              <ul>{index.ineligible.map((i: any) => <li key={i.symbol}><b>{i.symbol}</b><span>{i.reason}</span></li>)}</ul>
            </details>
            <p className="st-fine">{index.method.factors} {index.method.caps}</p>

            <div className="hm-card st-next">
              <span>Next, compare it with what you hold.</span>
              <button type="button" className="hm-btn" onClick={() => open("portfolio")}>Compare with your portfolio →</button>
            </div>
          </section>
        )}

        {/* Portfolio */}
        {view === "portfolio" && (
        <section id="portfolio" className="st-section st-pf-section">
          <div className="hm-card st-pf">
            <div className="st-pf-top">
              <span className="st-composer-label">My portfolio</span>
              <span className="st-readonly">Read-only</span>
            </div>
            <div className="hm-tabs st-source" role="tablist" aria-label="Portfolio source">
              <Glide />
              <button role="tab" aria-selected={source === "wallet"} className="hm-tab" onClick={() => setSource("wallet")}>Base wallet</button>
              <button role="tab" aria-selected={source === "manual"} className="hm-tab" onClick={() => setSource("manual")}>Enter holdings</button>
            </div>
            {source === "wallet" ? (
              <div className="st-pf-row">
                <input value={address} onChange={e => setAddress(e.target.value.trim())} placeholder="Paste a Base address" className="st-input st-mono" aria-label="Base address" spellCheck={false} />
              </div>
            ) : (
              <div className="st-pf-row">
                <input value={manual} onChange={e => setManual(e.target.value)} className="st-input" aria-label="Holdings in token units" placeholder="NVDA 4, MSFT 2" />
                <label className="st-cash"><span>Cash $</span><input type="number" value={cash} onChange={e => setCash(Number(e.target.value))} aria-label="Cash in USD" /></label>
              </div>
            )}
            <button type="button" className="hm-btn st-primary" disabled={busy === "pf" || (source === "wallet" && !address)} onClick={analyze}>
              {busy === "pf" ? <><span className="hdr-spin" aria-hidden="true" />Reading Base</> : index ? "Analyse and plan" : "Analyse"}
            </button>
            {!index && <button type="button" className="st-text-btn st-center" onClick={() => open("strategy")}>Build an index first to get a rebalancing plan</button>}
            {err && <p className="st-error" role="alert">{err}</p>}
            <p className="st-fine st-center">Autopsy never asks for a signature or moves funds.</p>
          </div>

          {pf?.empty && <section className="hm-card hm-blank" id="portfolio-result"><p>{pf.message}</p></section>}
          {pf && !pf.empty && (
            <div id="portfolio-result" className="st-pf-result">
              <div className="hm-stats">
                <Fig label="Portfolio value" value={fmtUsd(pf.total_value_usd)} hint={pf.wallet ? `${pf.wallet.address.slice(0, 6)}…${pf.wallet.address.slice(-4)}` : "Entered manually"} />
                <Fig label="Off target" value={pf.drift_pct !== null ? `${pf.drift_pct}%` : "—"} hint="Share of value to move" tone={pf.drift_pct > 10 ? "bad" : undefined} />
                <Fig label="Largest position" value={`${pf.risk.top_holding_pct ?? "—"}%`} />
                <Fig label="Volatility · 1y" value={pf.risk.volatility_pct ? `${pf.risk.volatility_pct}%` : "—"} />
              </div>

              <div className="st-split st-split-even">
                <div className="hm-card st-list">
                  <div className="hm-row st-pos hm-head" aria-hidden="true"><span>Position</span><span>Units</span><span>Value</span><span>Weight</span></div>
                  {pf.positions.map((p: any) => (
                    <div key={p.ticker} className="hm-row st-pos"><span className="hm-ticker">{p.ticker}</span><span className="hm-mono">{p.units}</span><span className="hm-mono">{fmtUsd(p.value_usd)}</span><span className="hm-mono">{p.weight_pct}%</span></div>
                  ))}
                  {pf.unknown_tickers?.length > 0 && <p className="st-fine st-pad">Not tokenized on Base: {pf.unknown_tickers.join(", ")}</p>}
                </div>

                <div className="hm-card st-list">
                  <div className="st-plan-head">
                    <span className="rv-label">Rebalancing plan</span>
                    {pf.rebalance_plan.length > 0 && (
                      <span className="st-plan-actions">
                        {pf.rebalance_plan.some((t: any) => t.bankr_prompt) && (
                          <button type="button" className="hm-btn-ghost st-bankr" disabled={!bankrLines.length} onClick={copyBankr}
                            title="Copy the approved trades Bankr supports, to run from your own Bankr wallet">Copy for Bankr</button>
                        )}
                        <button type="button" className="hm-btn" disabled={!approvedCount} onClick={exportApproved}>Export {approvedCount || ""} approved</button>
                      </span>
                    )}
                  </div>
                  {pf.rebalance_plan.length ? pf.rebalance_plan.map((t: any) => (
                    <label key={t.ticker} className="hm-row st-trade" data-on={!!approved[t.ticker]}>
                      <input type="checkbox" checked={!!approved[t.ticker]} onChange={e => setApproved(a => ({ ...a, [t.ticker]: e.target.checked }))} aria-label={`Approve ${t.action} ${t.ticker}`} />
                      <span className="st-check" aria-hidden="true" />
                      <span className="st-action" data-buy={t.action === "BUY"}>{t.action === "BUY" ? "Buy" : "Sell"}</span>
                      <span className="hm-ticker">{t.ticker}</span>
                      <span className="hm-mono">{fmtUsd(t.usd)}</span>
                      <span className="hm-meta hm-hide-sm st-trade-meta">{t.current_pct}% → {t.target_pct}%</span>
                      {contractOf(t.ticker) && <a className="st-contract" href={`https://basescan.org/token/${contractOf(t.ticker)}`} target="_blank" rel="noopener noreferrer"
                        onClick={e => e.stopPropagation()} aria-label={`${t.ticker} contract on BaseScan`}>BaseScan ↗</a>}
                      {t.base_market?.available && (
                        <em className="st-trade-pool" data-depth={t.base_market.depth}>
                          {t.base_market.has_dex_market
                            ? <><span className="st-long">Base pool {fmtUsd(t.base_market.liquidity_usd)} · this trade is {t.pool_share_pct < 0.01 ? "<0.01" : t.pool_share_pct}% of it</span>
                              <span className="st-short">{fmtUsd(t.base_market.liquidity_usd)} pool · {t.pool_share_pct < 0.01 ? "<0.01" : t.pool_share_pct}%</span></>
                            : <><span className="st-long">No Base DEX pool · place through your provider</span><span className="st-short">No Base pool</span></>}
                          {t.bankr_prompt && <b>Bankr</b>}
                        </em>
                      )}
                    </label>
                  )) : <p className="st-fine st-pad">{index ? "Within tolerance. No trades needed." : "Build an index to compare against."}</p>}
                  <p className="st-fine st-pad">{pf.disclaimer} Approve the trades you want, export them with their Base contract addresses, and place them with your tokenized-stock provider. Each contract can be checked on BaseScan. Autopsy never signs or moves funds.</p>
                  {copied && <p className="st-copied" role="status">{copied}</p>}
                  {bankrLines.length > 0 && (
                    <div className="st-bankr-box">
                      <span className="rv-label">Bankr instructions · approved trades</span>
                      <pre>{bankrLines.join("\n")}</pre>
                      <p className="st-fine">{pf.execution?.bankr} Run them in <a href="https://bankr.bot" target="_blank" rel="noopener noreferrer">Bankr ↗</a>; you confirm every trade there.</p>
                    </div>
                  )}
                  {pf.execution && <p className="st-fine st-pad">Pool depth: {pf.execution.liquidity_error || <>BaseStonk pair registry (<a href="https://basestonk.io" target="_blank" rel="noopener noreferrer">basestonk.io</a>). Trades without a Base pool are placed through your tokenized-stock provider.</>}</p>}
                </div>
              </div>
            </div>
          )}
        </section>
        )}

        <SiteFooter product="stocks" />
      </main>

      {researchFor && <ResearchSheet ticker={researchFor} data={research} onClose={() => setResearchFor("")} />}
      {/* phones and tablets: the island is the three steps of this page; switching products is in the header */}
      <BottomIsland label="Steps" active={view} items={[
        { k: "strategy", label: "Strategy", icon: Icons.strategy, onClick: () => open("strategy") },
        { k: "index", label: "Index", icon: Icons.index, onClick: () => open("index") },
        { k: "portfolio", label: "Portfolio", icon: Icons.portfolio, onClick: () => open("portfolio") },
      ]} />
    </div>
  );
}

function Fig({ label, value, hint, tone }: { label: string; value: React.ReactNode; hint?: React.ReactNode; tone?: "bad" }) {
  return (
    <div className="hm-stat hm-stat-static">
      <span className="hm-stat-label">{label}</span>
      <span className="hm-stat-value" data-tone={tone}>{typeof value === "string" || typeof value === "number" ? <CountUp value={String(value)} /> : value}</span>
      {hint && <span className="st-hint">{hint}</span>}
    </div>
  );
}

function Stepper({ label, v, on, min = 0, max = 100, step = 1, unit = "" }: { label: string; v: number; on: (v: number) => void; min?: number; max?: number; step?: number; unit?: string }) {
  const clamp = (x: number) => Math.max(min, Math.min(max, x));
  return (
    <div className="st-field">
      <span className="st-field-label">{label}</span>
      <div className="st-stepper">
        <button type="button" onClick={() => on(clamp(v - step))} aria-label={`Decrease ${label}`}>−</button>
        <input type="number" value={v} onChange={e => on(clamp(Number(e.target.value)))} aria-label={label} />
        {unit && <span>{unit}</span>}
        <button type="button" onClick={() => on(clamp(v + step))} aria-label={`Increase ${label}`}>+</button>
      </div>
    </div>
  );
}

function Segmented({ label, v, opts, names, on }: { label: string; v: string; opts: string[]; names?: Record<string, string>; on: (v: string) => void }) {
  return (
    <div className="st-field">
      <span className="st-field-label">{label}</span>
      <div className="hm-tabs st-seg" role="radiogroup" aria-label={label}>
        <Glide />
        {opts.map(o => <button key={o} type="button" role="radio" aria-checked={v === o} aria-selected={v === o} className="hm-tab" onClick={() => on(o)}>{names?.[o] || sentence(o)}</button>)}
      </div>
    </div>
  );
}

const RANGES = ["1D", "1W", "1M", "3M", "1Y", "5Y"] as const;
const RANGE_LABEL: Record<string, string> = { "1D": "Today", "1W": "Past week", "1M": "Past month", "3M": "Past 3 months", "1Y": "Past year", "5Y": "Past 5 years" };

/** A live price chart: pick a range; short ranges refresh on their own while the sheet is open and the market trades. */
function PriceChart({ ticker }: { ticker: string }) {
  const [rng, setRng] = useState<string>("1D");
  const [c, setC] = useState<any>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true, timer = 0;
    const live = rng === "1D" || rng === "1W";
    const load = async () => {
      const r = await fetch(`/api/stocks/chart/${ticker}?range=${rng}`).then(x => (x.ok ? x.json() : null)).catch(() => null);
      if (!alive) return;
      if (r) { setC(r); setFailed(false); } else setFailed(true);
      if (live) timer = window.setTimeout(tick, r?.market_open ? 30000 : 300000);
    };
    const tick = () => { if (document.hidden) { timer = window.setTimeout(tick, 30000); return; } load(); };
    load();
    return () => { alive = false; window.clearTimeout(timer); };
  }, [ticker, rng]);
  const shown = c && c.range === rng ? c : null;
  const up = (shown?.change ?? 0) >= 0;
  const tone = up ? "#c4dea8" : "#ef7a6f";
  const sign = up ? "+" : "−";
  // times in the exchange's own zone, as trading apps show them ("Wed 4:00 PM EST")
  const asOf = shown?.as_of ? new Date(shown.as_of * 1000).toLocaleString("en-US", { timeZone: shown.tz || "America/New_York",
    weekday: shown?.market_open ? undefined : "short", hour: "numeric", minute: "2-digit", timeZoneName: "short" }) : "";
  const live = rng === "1D" || rng === "1W";
  return (
    <div className="st-sheet-block st-price">
      <div className="st-price-head">
        <div>
          <span className="st-price-now">{shown?.price != null ? `$${Number(shown.price).toFixed(2)}` : <span className="hm-skel hm-skel-num" />}</span>
          {shown?.change != null && (
            <span className="st-price-chg" style={{ color: tone }}>
              {sign}${Math.abs(shown.change).toFixed(2)} ({sign}{Math.abs(shown.change_pct).toFixed(2)}%) <em>{RANGE_LABEL[rng]}</em>
            </span>
          )}
        </div>
        {shown && (
          <span className="st-live-dot" data-on={!!shown.market_open && live}>
            <i aria-hidden="true" />{shown.market_open ? (live ? `Live · ${asOf}` : `Open · ${asOf}`) : `Closed · ${asOf}`}
          </span>
        )}
      </div>
      {failed && !shown ? <p className="st-fine">Price data is unavailable right now.</p> :
        shown?.points?.length > 1 ? (
          <LineChart key={rng} series={shown.points} keys={["close"]} colors={[tone]} height={160} baseline={rng === "1D" ? shown.baseline : null}
            intraday={live} format={(v: number) => `$${v.toFixed(2)}`} />
        ) : <div className="st-price-wait" />}
      <div className="st-ranges" role="tablist" aria-label="Chart range">
        {RANGES.map(r => (
          <button key={r} type="button" role="tab" aria-selected={rng === r} className="st-range" onClick={() => setRng(r)}>{r}</button>
        ))}
      </div>
      <span className="st-fine">Underlying stock price · {shown?.exchange || "Yahoo Finance"}. The Base token tracks it at its multiplier.</span>
    </div>
  );
}

/** Where the stock token actually trades on chain: pool depth and oracle price from BaseStonk, and whether Bankr can trade it. */
function OnBase({ m, symbol }: { m: any; symbol: string }) {
  if (!m.available) return (
    <div className="st-sheet-block"><span className="rv-label">On Base</span>
      <p className="st-fine">{m.error ? "On-chain market data is unavailable right now (BaseStonk API)." : `BaseStonk does not list ${symbol} yet.`}</p></div>
  );
  return (
    <div className="st-sheet-block">
      <span className="rv-label">On Base</span>
      <dl className="st-onchain">
        <div><dt>DEX liquidity</dt><dd data-depth={m.depth}>{m.has_dex_market ? <>{fmtUsd(m.liquidity_usd)} <em>{m.depth === "deep" ? "deep" : "thin"}</em></> : "No pool yet"}</dd></div>
        <div><dt>Token price · oracle</dt><dd>{m.oracle_price_usd != null ? `$${Number(m.oracle_price_usd).toFixed(2)}` : "—"}</dd></div>
        <div><dt>Paired launches</dt><dd>{m.paired_launches ?? 0} <em>on BaseStonk</em></dd></div>
        <div><dt>Bankr</dt><dd>{m.bankr ? "Tradable" : "Not listed"}</dd></div>
      </dl>
      <p className="st-fine">
        {m.has_dex_market
          ? `${symbol} trades in DEX pools on Base, so it can be bought on chain.`
          : `${symbol} has no DEX pool on Base yet, so it can't be bought on chain with ETH or USDC. Buy it through your tokenized-stock provider.`}
        {" "}Pools, oracle price and launches from the <a href="https://basestonk.io" target="_blank" rel="noopener noreferrer">BaseStonk</a> registry.
        {m.bankr ? <> Bankr trades it on Base from your own wallet (<a href="https://bankr.bot" target="_blank" rel="noopener noreferrer">bankr.bot</a>; not in the US or UK).</> : null}
      </p>
    </div>
  );
}

function ResearchSheet({ ticker, data, onClose }: { ticker: string; data: any; onClose: () => void }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  const f = data?.fundamentals;
  const m = data?.memo?.memo;
  return (
    <div className="st-scrim" onClick={onClose}>
      <aside className="hm st-sheet" onClick={e => e.stopPropagation()} role="dialog" aria-label={`Research on ${ticker}`}>
        <header className="st-sheet-head">
          <div className="hm-asset">
            {data?.token?.icon_url && <img src={data.token.icon_url} alt="" className="st-icon" draggable={false} />}
            <span className="hm-asset-text">
              <span className="st-sheet-title">{data?.token?.name || ticker}</span>
              <span className="st-row-sub">{ticker}{data?.token?.sector ? ` · ${data.token.sector}` : ""}</span>
            </span>
          </div>
          <button type="button" className="st-close" onClick={onClose} aria-label="Close">✕</button>
        </header>

        <div className="st-sheet-body st-sheet-chart"><PriceChart ticker={ticker} /></div>

        {!data && <div className="st-sheet-wait"><span className="hdr-spin" aria-hidden="true" />Reading fundamentals and news</div>}
        {data?.error && <p className="st-fine st-pad">Research is unavailable for this stock right now.</p>}
        {data && !data.error && (
          <div className="st-sheet-body">
            {data.base_market && <OnBase m={data.base_market} symbol={data.token?.symbol || `${ticker}c`} />}
            {f && (
              <div className="st-sheet-figs">
                <Fig label={`Revenue · FY${String(f.fiscal_year_end).slice(2, 4)}`} value={fmtUsd(f.revenue)} hint={<Pct v={f.revenue_growth_pct} />} />
                <Fig label="Net margin" value={f.net_margin_pct != null ? `${f.net_margin_pct.toFixed(1)}%` : "—"} />
                <Fig label="P/E" value={f.pe_ttm != null ? f.pe_ttm.toFixed(1) : "—"} />
              </div>
            )}
            {m && (
              <div className="st-sheet-block">
                <span className="rv-label">Research note</span>
                <p className="st-memo">{m.summary}</p>
                {m.strengths?.length > 0 && <ul className="st-points" data-kind="up">{m.strengths.map((s: string, i: number) => <li key={i}>{s}</li>)}</ul>}
                {m.risks?.length > 0 && <ul className="st-points" data-kind="down">{m.risks.map((s: string, i: number) => <li key={i}>{s}</li>)}</ul>}
                <p className="st-fine">{data.memo.mode === "ai" ? "Written by AI from cited evidence only." : "Generated from the evidence by rule."}</p>
              </div>
            )}
            {(f?.latest_quarter || data.flags?.length > 0) && (
              <div className="st-sheet-block">
                {f?.latest_quarter && <p className="st-line">Quarter to {f.latest_quarter}: revenue {fmtUsd(f.latest_quarter_revenue)}, {fmtPct(f.quarterly_revenue_yoy_pct)} y/y</p>}
                {data.flags?.length > 0 && <p className="st-line"><span>Watch for</span> {data.flags.map((x: any) => x.detail).join("; ")}</p>}
              </div>
            )}
            {data.news?.length > 0 && (
              <div className="st-sheet-block">
                <span className="rv-label">News</span>
                <ul className="st-news">{data.news.map((n: any, i: number) => (
                  <li key={i}><a href={n.url} target="_blank" rel="noopener noreferrer">{n.title}</a><span>{n.publisher} · {fmtTime(n.published_at)}</span></li>
                ))}</ul>
              </div>
            )}
            <p className="st-fine">Data: Yahoo Finance · Contract {data.token?.contract_address}</p>
          </div>
        )}
      </aside>
    </div>
  );
}
