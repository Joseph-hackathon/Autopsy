"use client";

import { getJSON, postJSON } from "@/lib/getJSON";
import { useEffect, useMemo, useState } from "react";
import BackgroundEffects from "@/components/BackgroundEffects";
import { LineChart, SiteFooter, SiteHeader, fmtPct, fmtTime, fmtUsd } from "@/components/v3/ui";
import { CountUp, Glide } from "@/components/home/Motion";
import AmbientLight from "@/components/AmbientLight";
import BottomIsland, { Icons } from "@/components/BottomIsland";

type Net = "base" | "solana";
type View = "strategy" | "index" | "portfolio" | "market";
const NET_NAME: Record<Net, string> = { base: "Base", solana: "Solana" };
const NET_ISSUERS: Record<Net, string> = { base: "Coinbase", solana: "xStocks · Ondo" };
const EXAMPLES: Record<Net, string[]> = {
  base: [
    "A 10-stock AI and semiconductor index, max 15% per stock, keep 10% cash, exclude Intel, conservative",
    "Equal weight healthcare and consumer staples, no tobacco, 8 stocks",
    "Aggressive growth, 12 names, avoid crypto and EVs, include Apple, max 30% per sector",
  ],
  solana: [
    "AI and semiconductor stocks, only stocks tradable on Solana, within 1% of fair value, max 20% per stock",
    "Equal weight healthcare, staples and index funds, 8 stocks, only stocks tradable on Solana",
    "Aggressive growth, 10 names, include Tesla, avoid crypto, max 30% per sector",
  ],
};
const EXAMPLE_LABELS = ["AI & semiconductors", "Defensive staples", "Aggressive growth"];
const INDEX_KEY: Record<Net, string> = { base: "stock_autopsy_index", solana: "stock_autopsy_index_solana" };

const post = (url: string, body: any) => postJSON(url, body);

function parseHoldings(text: string): Record<string, number> {
  const out: Record<string, number> = {};
  for (const m of text.matchAll(/([A-Za-z.]{1,8})\s*[:=]?\s*([\d.]+)/g)) out[m[1].toUpperCase()] = (out[m[1].toUpperCase()] || 0) + parseFloat(m[2]);
  return out;
}

const sentence = (s: string) => { const t = String(s || "").replace(/_/g, " ").toLowerCase(); return t.charAt(0).toUpperCase() + t.slice(1); };
const Pct = ({ v }: { v?: number | null }) => <span className="st-delta" data-up={v != null && v >= 0}>{fmtPct(v)}</span>;
/** Depth of a stock token's DEX pools: BaseStonk on Base, CoinGecko on-chain data on Solana. */
function PoolTag({ m, net = "base" }: { m: any; net?: Net }) {
  if (!m?.available) return null;
  const src = net === "solana" ? "CoinGecko on-chain data" : "BaseStonk";
  return <span className="st-pool" data-depth={m.depth} title={m.has_dex_market ? `DEX liquidity on ${NET_NAME[net]} (${src})` : `No DEX pool on ${NET_NAME[net]} yet (${src})`}>
    {m.has_dex_market ? `${fmtUsd(m.liquidity_usd)} pool` : "No pool"}</span>;
}
/** How far a token's DEX price sits from the stock price x its multiplier. */
function GapTag({ v, short = false }: { v?: number | null; short?: boolean }) {
  if (v == null) return null;
  const sign = v > 0 ? "+" : v < 0 ? "−" : "";
  return <span className="st-gap-tag" data-dir={Math.abs(v) < 0.5 ? "flat" : v > 0 ? "up" : "down"} title="DEX price vs fair value (stock price x multiplier)">
    {sign}{Math.abs(v).toFixed(2)}%{short ? "" : " vs fair"}</span>;
}
const BaseMark = ({ size = 15 }: { size?: number }) => (
  <svg className="st-base-mark" width={size} height={size} viewBox="0 0 111 111" aria-hidden="true"><path d="M54.921 110.034C85.359 110.034 110.034 85.402 110.034 55.017C110.034 24.6319 85.359 0 54.921 0C26.0432 0 2.35281 22.1714 0 50.3923H72.8467V59.6416H0C2.35281 87.8625 26.0432 110.034 54.921 110.034Z" /></svg>
);
const SolMark = ({ size = 15 }: { size?: number }) => (
  <svg className="st-sol-mark" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true"><path d="M6.2 5h15.3l-3.7 3.6H2.5zM2.5 10.2h15.3l3.7 3.6H6.2zM6.2 15.4h15.3l-3.7 3.6H2.5z" /></svg>
);
const NetMark = ({ net, size }: { net: Net; size?: number }) => (net === "solana" ? <SolMark size={size} /> : <BaseMark size={size} />);
const Chevron = () => <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>;

export default function StockAutopsy() {
  const [universe, setUniverse] = useState<any>(null);
  const [net, setNet] = useState<Net>("base");
  const [netReady, setNetReady] = useState(false);
  const [instructions, setInstructions] = useState(EXAMPLES.base[0]);
  const [rules, setRules] = useState<any>(null);
  const [showRules, setShowRules] = useState(false);
  const [view, setView] = useState<View>("strategy");
  const [mkt, setMkt] = useState<any>(null);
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

  // everything on the page follows the network: its universe, its saved index and its market
  useEffect(() => {
    if (!netReady) return;
    let alive = true;
    /* eslint-disable react-hooks/set-state-in-effect -- switching network resets what belongs to the other one */
    setUniverse(null); setMkt(null); setPf(null); setApproved({}); setShowRules(false);
    let restored: any = null;
    try { const saved = localStorage.getItem(INDEX_KEY[net]); restored = saved ? JSON.parse(saved) : null; } catch { restored = null; }
    setIndex(restored); setRules(restored?.constraints || null);
    /* eslint-enable react-hooks/set-state-in-effect */
    getJSON(`/api/stocks/universe?network=${net}`).then(d => alive && setUniverse(d));
    getJSON(`/api/stocks/market?network=${net}`).then(d => alive && setMkt(d || { error: true }));
    return () => { alive = false; };
  }, [net, netReady]);

  // after a failed load (weak connection), fetch again on request, and on its own when the device comes back online
  const reload = () => {
    if (!universe) getJSON(`/api/stocks/universe?network=${net}`).then(d => d && setUniverse(d));
    if (!mkt || mkt.error) { setMkt(null); getJSON(`/api/stocks/market?network=${net}`).then(d => setMkt(d || { error: true })); }
  };
  useEffect(() => {
    const on = () => reload();
    window.addEventListener("online", on);
    return () => window.removeEventListener("online", on);
  });

  const live = useMemo(() => (universe?.tokens || []).filter((t: any) => t.total_supply > 0), [universe]);
  const go = (id: string) => setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
  // each step and network has its own address (?net=solana&step=market), so links can be shared and Back / Forward work
  const urlFor = (v: View, n: Net) => {
    const q = new URLSearchParams();
    if (n !== "base") q.set("net", n);
    if (v !== "strategy") q.set("step", v);
    return `/stocks${q.toString() ? `?${q}` : ""}`;
  };
  const open = (v: View) => {
    const url = urlFor(v, net);
    if (window.location.pathname + window.location.search !== url) window.history.pushState({ step: v }, "", url);
    setView(v); window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const switchNet = (n: Net) => {
    if (n === net) return;
    setNet(n); setAddress(""); setErr("");
    localStorage.setItem("stock_autopsy_net", n);
    if (EXAMPLES[net].includes(instructions)) setInstructions(EXAMPLES[n][EXAMPLES[net].indexOf(instructions)]);
    const v = view === "index" ? "strategy" : view;  // the other network has its own index
    setView(v);
    window.history.replaceState({ step: v }, "", urlFor(v, n));
  };
  useEffect(() => {
    const read = () => {
      const q = new URLSearchParams(window.location.search);
      const st = q.get("step");
      const n: Net = q.get("net") === "solana" || (!q.get("net") && localStorage.getItem("stock_autopsy_net") === "solana") ? "solana" : "base";
      return { v: (st === "index" || st === "portfolio" || st === "market" ? st : "strategy") as View, n };
    };
    /* eslint-disable react-hooks/set-state-in-effect -- a reload or shared link opens its network and step */
    const first = read();
    setView(first.v); setNet(first.n); setNetReady(true);
    if (first.n !== "base") setInstructions(EXAMPLES[first.n][0]);
    /* eslint-enable react-hooks/set-state-in-effect */
    const onPop = () => { const r = read(); setView(r.v); setNet(r.n); window.scrollTo({ top: 0 }); };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const readRules = async () => {
    if (showRules && rules) { setShowRules(false); return; }
    setBusy("parse"); setErr("");
    try { setRules(await post("/api/stocks/strategy/parse", { instructions, network: net })); setShowRules(true); } catch (e: any) { setErr(e.message); }
    setBusy("");
  };
  const build = async (useRules: boolean) => {
    setBusy("build"); setErr("");
    try {
      const d = await post("/api/stocks/index/build", useRules && rules ? { constraints: { ...rules, network: net }, network: net } : { instructions, network: net });
      setIndex(d); setRules(d.constraints); setPf(null); setShowRules(false);
      localStorage.setItem(INDEX_KEY[net], JSON.stringify(d));
      open("index");
    } catch (e: any) { setErr(e.message); }
    setBusy("");
  };
  const openResearch = async (ticker: string) => {
    setResearchFor(ticker); setResearch(null);
    const r = await getJSON(`/api/stocks/research/${encodeURIComponent(ticker)}?network=${net}`);
    setResearch(r || { error: true });
  };
  const connect = async () => {
    if (net === "solana") {
      // read-only: the wallet shares its public address; nothing is signed
      const sol = (window as any).phantom?.solana || (window as any).solflare || (window as any).solana;
      if (!sol?.connect) { setErr("No Solana wallet found. Install Phantom or Solflare, or paste a Solana address."); return; }
      try {
        const r = await sol.connect();
        const pk = (r?.publicKey || sol.publicKey)?.toString();
        if (!pk) throw new Error("The wallet did not share an address.");
        setAddress(pk); setSource("wallet"); setErr("");
      } catch (e: any) { setErr(e?.message || "Wallet connection was declined."); }
      return;
    }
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
        address: useWallet ? address : undefined, holdings: useWallet ? undefined : parseHoldings(manual), network: net,
        cash_usd: Number(cash) || 0, target: index ? { holdings: index.holdings, cash_pct: index.cash_pct, network: net } : undefined,
      }));
      go("portfolio-result");
    } catch (e: any) { setErr(e.message); }
    setBusy("");
  };
  const exportApproved = () => {
    const rows = (pf?.rebalance_plan || []).filter((t: any) => approved[t.ticker]);
    const tokens: Record<string, any> = Object.fromEntries(live.map((t: any) => [t.ticker, t]));
    const csv = (net === "solana"
      ? ["action,token,issuer,mint,units,usd,current_pct,target_pct,solana_dex_liquidity_usd,share_of_pool_pct,jupiter_price_impact_pct,jupiter_route,jupiter_swap_url",
        ...rows.map((t: any) => [t.action, t.symbol || tokens[t.ticker]?.symbol || t.ticker, tokens[t.ticker]?.issuer_name || "", t.mint || tokens[t.ticker]?.mint || "",
          t.units, t.usd, t.current_pct, t.target_pct, t.solana_market?.liquidity_usd ?? "", t.pool_share_pct ?? "", t.jupiter?.price_impact_pct ?? "",
          `"${(t.jupiter?.route || []).join(" > ")}"`, t.jupiter?.swap_url || ""].join(","))]
      : ["action,token,contract_address,units,usd,current_pct,target_pct,base_dex_liquidity_usd,share_of_pool_pct,bankr_instruction",
        ...rows.map((t: any) => [t.action, tokens[t.ticker]?.symbol || t.ticker, tokens[t.ticker]?.contract_address || "", t.units, t.usd, t.current_pct, t.target_pct,
          t.base_market?.liquidity_usd ?? "", t.pool_share_pct ?? "", t.bankr_prompt ? `"${t.bankr_prompt}"` : ""].join(","))]).join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = `approved-rebalance-plan-${net}.csv`;
    a.click();
  };
  const exportIndex = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(index, null, 2)], { type: "application/json" }));
    a.download = `stock-autopsy-index-${net}.json`;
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
  const steps: { k: View; label: string; done: boolean; ready: boolean }[] = [
    { k: "strategy", label: "Strategy", done: !!index, ready: true },
    { k: "index", label: "Index", done: !!index, ready: !!index },
    { k: "portfolio", label: "My portfolio", done: !!pf && !pf.empty, ready: true },
    { k: "market", label: "Market", done: false, ready: true },
  ];
  const where = NET_NAME[net];

  const marketPick = (
    <div className="st-pick" role="radiogroup" aria-label="Market" data-compact={view !== "strategy"}>
      {(["base", "solana"] as Net[]).map(n => (
        <button key={n} type="button" role="radio" aria-checked={net === n} data-net={n} onClick={() => switchNet(n)}
          aria-label={`${NET_NAME[n]}: ${NET_ISSUERS[n]}${net === n && live.length ? `, ${live.length} stocks` : ""}`}>
          <span className="st-pick-mark"><NetMark net={n} size={18} /></span>
          <span className="st-pick-text">
            <b>{NET_NAME[n]}</b>
            <small>{NET_ISSUERS[n]}{net === n && live.length > 0 && <span className="st-pick-count"> · <em>{live.length} stocks</em></span>}</small>
          </span>
        </button>
      ))}
    </div>
  );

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
          <button type="button" className="st-wallet" data-on={!!address} data-net={net} onClick={address ? () => open("portfolio") : connect}
            aria-label={address ? `Wallet ${address.slice(0, 6)}…${address.slice(-4)}, open portfolio` : `Connect a ${where} wallet`}>
            <NetMark net={net} size={16} />
            {address ? <><i className="st-wallet-dot" aria-hidden="true" /><span className="st-wallet-text">{`${address.slice(0, 6)}…${address.slice(-4)}`}</span></>
              : <span className="st-wallet-text">Connect wallet</span>}
          </button>
        </div>} />

      <main className="hm st flex-1 w-full max-w-[1180px] mx-auto px-4 md:px-6 relative z-10" data-net={net}>
        {/* Steps: one view at a time */}
        <section id="strategy" className="st-intro" data-compact={view !== "strategy"} data-view={view}>
          {(view === "strategy" || (view === "index" && !index)) && (
            <>
              <h1 className="st-title">Build your index.<br />Understand your risk.<br />Manage your portfolio.</h1>
              <p className="st-sub">Tokenized stocks, read on chain</p>
            </>
          )}
          {marketPick}
          <div className="hm-tabs st-stepper-nav" role="tablist" aria-label="Steps">
            <Glide />
            {steps.map((st, i) => (
              <button key={st.k} type="button" role="tab" className="hm-tab" aria-selected={view === st.k} disabled={!st.ready} onClick={() => open(st.k)}>
                {st.k === "market" ? <span className="st-step-n st-step-live" aria-hidden="true"><i /></span>
                  : <span className="st-step-n" data-done={st.done}>{st.done ? "✓" : i + 1}</span>}{st.label}
              </button>
            ))}
          </div>

          {(view === "strategy" || (view === "index" && !index)) && (
          <div className="st-composer hm-card">
            <label className="st-composer-label" htmlFor="strategy-input">Describe your index</label>
            <textarea id="strategy-input" value={instructions} onChange={e => setInstructions(e.target.value)} rows={3} className="st-textarea" spellCheck={false} />
            <div className="st-examples">
              {EXAMPLES[net].map((x, i) => (
                <button key={x} type="button" className="hm-chip" aria-pressed={instructions === x} data-on={instructions === x} onClick={() => setInstructions(x)}>{EXAMPLE_LABELS[i]}</button>
              ))}
            </div>

            {showRules && rules && (
              <div className="st-rules">
                <div className="st-rules-grid">
                  <Stepper label="Stocks" v={rules.holdings} min={3} max={30} on={v => setRules((c: any) => ({ ...c, holdings: v, holdings_explicit: true }))} />
                  <Stepper label="Max per stock" unit="%" v={rules.max_weight_pct} min={1} max={100} on={v => set("max_weight_pct", v)} />
                  <Stepper label="Max per sector" unit="%" v={rules.max_sector_pct} min={5} max={100} step={5} on={v => set("max_sector_pct", v)} />
                  <Stepper label="Cash" unit="%" v={rules.cash_reserve_pct} min={0} max={50} on={v => set("cash_reserve_pct", v)} />
                </div>
                <Segmented label="Weighting" v={rules.weighting} opts={["inverse_volatility", "equal", "score"]} names={{ inverse_volatility: "Lower volatility", equal: "Equal", score: "By score" }} on={v => set("weighting", v)} />
                <Segmented label="Risk" v={rules.risk_profile} opts={["conservative", "balanced", "aggressive"]} on={v => set("risk_profile", v)} />
                <Segmented label="On-chain market" v={rules.require_base_market ? "dex" : "any"} opts={["any", "dex"]}
                  names={{ any: `Any ${where} token`, dex: `Has a ${where} DEX pool` }} on={v => set("require_base_market", v === "dex")} />
                {net === "solana" && (() => {
                  const cur = rules.max_premium_pct ? String(rules.max_premium_pct) : "any";
                  const opts = ["any", "0.5", "1", "2"].concat(["any", "0.5", "1", "2"].includes(cur) ? [] : [cur]);
                  return <Segmented label="Gap to fair value" v={cur} opts={opts}
                    names={Object.fromEntries(opts.map(o => [o, o === "any" ? "Any" : `Within ${o}%`]))}
                    on={v => set("max_premium_pct", v === "any" ? null : Number(v))} />;
                })()}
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
          {view === "strategy" && <MarketTeaser m={mkt} net={net} onOpen={() => open("market")} />}
        </section>

        {/* Market: the on-chain stock market, read live */}
        {view === "market" && <MarketView m={mkt} net={net} onResearch={openResearch} onRetry={reload} />}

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
                        <span className="hm-asset-name" title={h.issuer_name ? `${h.symbol} · ${h.issuer_name}` : undefined}>{net === "solana" ? h.symbol : h.ticker}<em>{h.forced ? "required" : ""}</em></span>
                        <span className="st-row-sub"><PoolTag m={h.solana_market || h.base_market} net={net} />
                          {h.solana_market?.premium_pct != null && <GapTag v={h.solana_market.premium_pct} short />}{h.name} · {h.sector}</span>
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
              <button role="tab" aria-selected={source === "wallet"} className="hm-tab" onClick={() => setSource("wallet")}>{where} wallet</button>
              <button role="tab" aria-selected={source === "manual"} className="hm-tab" onClick={() => setSource("manual")}>Enter holdings</button>
            </div>
            {source === "wallet" ? (
              <div className="st-pf-row">
                <input value={address} onChange={e => setAddress(e.target.value.trim())} placeholder={`Paste a ${where} address`} className="st-input st-mono" aria-label={`${where} address`} spellCheck={false} />
              </div>
            ) : (
              <div className="st-pf-row">
                <input value={manual} onChange={e => setManual(e.target.value)} className="st-input" aria-label="Holdings in token units" placeholder={net === "solana" ? "NVDAx 4, MSFTx 2" : "NVDA 4, MSFT 2"} />
                <label className="st-cash"><span>Cash $</span><input type="number" value={cash} onChange={e => setCash(Number(e.target.value))} aria-label="Cash in USD" /></label>
              </div>
            )}
            <button type="button" className="hm-btn st-primary" disabled={busy === "pf" || (source === "wallet" && !address)} onClick={analyze}>
              {busy === "pf" ? <><span className="hdr-spin" aria-hidden="true" />Reading {where}</> : index ? "Analyse and plan" : "Analyse"}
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
                  {pf.unknown_tickers?.length > 0 && <p className="st-fine st-pad">Not tokenized on {where}: {pf.unknown_tickers.join(", ")}</p>}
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
                      <span className="hm-ticker">{t.symbol || t.ticker}</span>
                      <span className="hm-mono">{fmtUsd(t.usd)}</span>
                      <span className="hm-meta hm-hide-sm st-trade-meta">{t.current_pct}% → {t.target_pct}%</span>
                      {net === "solana"
                        ? t.jupiter?.swap_url && <a className="st-contract" href={t.jupiter.swap_url} target="_blank" rel="noopener noreferrer"
                          onClick={e => e.stopPropagation()} aria-label={`${t.action === "BUY" ? "Buy" : "Sell"} ${t.symbol || t.ticker} on Jupiter`}>Jupiter ↗</a>
                        : contractOf(t.ticker) && <a className="st-contract" href={`https://basescan.org/token/${contractOf(t.ticker)}`} target="_blank" rel="noopener noreferrer"
                          onClick={e => e.stopPropagation()} aria-label={`${t.ticker} contract on BaseScan`}>BaseScan ↗</a>}
                      {t.solana_market?.available && (
                        <em className="st-trade-pool" data-depth={t.solana_market.depth} data-impact={(t.jupiter?.price_impact_pct ?? 0) >= 1 ? "high" : undefined}>
                          {(t.jupiter?.price_impact_pct ?? 0) >= 1 && t.jupiter?.effective_price_usd && t.solana_market.fair_value_usd
                            ? <span className="st-long">Fills at ${Number(t.jupiter.effective_price_usd).toFixed(2)} vs fair ${Number(t.solana_market.fair_value_usd).toFixed(2)} · thin near the price</span>
                            : t.solana_market.has_dex_market
                            ? <span className="st-long">Solana pool {fmtUsd(t.solana_market.liquidity_usd)} · {t.pool_share_pct < 0.01 ? "<0.01" : t.pool_share_pct}% of it</span>
                            : <span className="st-long">No Solana DEX pool deeper than $10k</span>}
                          <span className="st-short">{t.solana_market.has_dex_market ? `${fmtUsd(t.solana_market.liquidity_usd)} pool` : "No pool"}</span>
                          {t.jupiter?.available
                            ? <b title={`Jupiter route: ${(t.jupiter.route || []).join(" → ")}`}>Impact {t.jupiter.price_impact_pct < 0.01 ? "<0.01" : t.jupiter.price_impact_pct.toFixed(2)}%</b>
                            : <b data-off="true">No route</b>}
                        </em>
                      )}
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
                  <p className="st-fine st-pad">{pf.disclaimer} {net === "solana"
                    ? "Approve the trades you want, then open each on Jupiter: the link fills in the pair, and you review and sign in your own wallet. Autopsy never signs or moves funds."
                    : "Approve the trades you want, export them with their Base contract addresses, and place them with your tokenized-stock provider. Each contract can be checked on BaseScan. Autopsy never signs or moves funds."}</p>
                  {copied && <p className="st-copied" role="status">{copied}</p>}
                  {bankrLines.length > 0 && (
                    <div className="st-bankr-box">
                      <span className="rv-label">Bankr instructions · approved trades</span>
                      <pre>{bankrLines.join("\n")}</pre>
                      <p className="st-fine">{pf.execution?.bankr} Run them in <a href="https://bankr.bot" target="_blank" rel="noopener noreferrer">Bankr ↗</a>; you confirm every trade there.</p>
                    </div>
                  )}
                  {pf.execution && net === "solana" && <p className="st-fine st-pad">{pf.execution.note} Pool depth: {pf.execution.liquidity_source}.</p>}
                  {pf.execution && net !== "solana" && <p className="st-fine st-pad">Pool depth: {pf.execution.liquidity_error || <>BaseStonk pair registry (<a href="https://basestonk.io" target="_blank" rel="noopener noreferrer">basestonk.io</a>). Trades without a Base pool are placed through your tokenized-stock provider.</>}</p>}
                </div>
              </div>
            </div>
          )}
        </section>
        )}

        <SiteFooter product="stocks" network={net} />
      </main>

      {researchFor && <ResearchSheet ticker={researchFor} data={research} net={net} onClose={() => setResearchFor("")} />}
      {/* phones and tablets: the island is the three steps of this page; switching products is in the header */}
      <BottomIsland label="Steps" active={view} items={[
        { k: "strategy", label: "Strategy", icon: Icons.strategy, onClick: () => open("strategy") },
        { k: "index", label: "Index", icon: Icons.index, onClick: () => open("index") },
        { k: "portfolio", label: "Portfolio", icon: Icons.portfolio, onClick: () => open("portfolio") },
        { k: "market", label: "Market", icon: Icons.market, onClick: () => open("market") },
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
function PriceChart({ ticker, net }: { ticker: string; net: Net }) {
  const [rng, setRng] = useState<string>("1D");
  const [c, setC] = useState<any>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let alive = true, timer = 0;
    const live = rng === "1D" || rng === "1W";
    const load = async () => {
      const r = await getJSON(`/api/stocks/chart/${encodeURIComponent(ticker)}?range=${rng}&network=${net}`);
      if (!alive) return;
      if (r) { setC(r); setFailed(false); } else setFailed(true);
      if (live) timer = window.setTimeout(tick, r?.market_open ? 30000 : 300000);
    };
    const tick = () => { if (document.hidden) { timer = window.setTimeout(tick, 30000); return; } load(); };
    load();
    return () => { alive = false; window.clearTimeout(timer); };
  }, [ticker, rng, net]);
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
      <span className="st-fine">Underlying stock price · {shown?.exchange || "Yahoo Finance"}. The {NET_NAME[net]} token tracks it at its multiplier.</span>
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

function ResearchSheet({ ticker, data, net, onClose }: { ticker: string; data: any; net: Net; onClose: () => void }) {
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

        <div className="st-sheet-body st-sheet-chart"><PriceChart ticker={ticker} net={net} /></div>

        {!data && <div className="st-sheet-wait"><span className="hdr-spin" aria-hidden="true" />Reading fundamentals and news</div>}
        {data?.error && <p className="st-fine st-pad">Research is unavailable for this stock right now.</p>}
        {data && !data.error && (
          <div className="st-sheet-body">
            {data.solana && <OnSolana s={data.solana} ticker={data.token?.ticker || ticker} />}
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
            <p className="st-fine">Data: Yahoo Finance{data.solana ? " · CoinGecko · Solana RPC" : ""} · {net === "solana" ? "Mint" : "Contract"} {data.token?.contract_address}</p>
          </div>
        )}
      </aside>
    </div>
  );
}

/** Today's on-chain market in three lines, on the Strategy step, so the numbers come before the index. */
function MarketTeaser({ m, net, onOpen }: { m: any; net: Net; onOpen: () => void }) {
  if (m?.error) return null;
  const top = (m?.insights || []).filter((i: any) => i.id !== "empty").slice(0, 3);
  if (m && !top.length) return null;
  return (
    <div className="hm-card st-teaser" aria-busy={!m}>
      <div className="st-teaser-head">
        <span className="rv-label"><i className="st-live-pip" aria-hidden="true" />{NET_NAME[net]} market, live</span>
        <button type="button" className="st-text-btn" onClick={onOpen}>Open the market →</button>
      </div>
      {m ? (
        <ul>{top.map((i: any) => <li key={i.id} data-tone={i.tone}><b>{i.title}</b><span>{i.body}</span></li>)}</ul>
      ) : (
        <ul>{[0, 1, 2].map(k => <li key={k}><span className="hm-skel hm-skel-line" style={{ width: `${70 - k * 12}%` }} /></li>)}</ul>
      )}
    </div>
  );
}

const SORTS = { liquidity: "Liquidity", gap: "Gap to fair value", volume: "24h volume" } as const;

/** The on-chain stock market: where liquidity sits, how far prices drift from the stocks, what issuers can do, in plain words. */
function MarketView({ m, net, onResearch, onRetry }: { m: any; net: Net; onResearch: (ticker: string) => void; onRetry: () => void }) {
  const [issuer, setIssuer] = useState("all");
  const [sort, setSort] = useState<keyof typeof SORTS>("liquidity");
  const [onlyLive, setOnlyLive] = useState(true);
  const [all, setAll] = useState(false);
  const [copied, setCopied] = useState("");
  const where = NET_NAME[net];
  if (!m) return <section className="st-section"><div className="st-sheet-wait"><span className="hdr-spin" aria-hidden="true" />Reading the {where} market</div></section>;
  if (m.error) return <section className="st-section"><div className="hm-card hm-blank"><p>Market data didn&apos;t load. This is usually the connection.</p>
    <button type="button" className="hm-btn-ghost" style={{ marginTop: 14 }} onClick={onRetry}>Try again</button></div></section>;

  const t = m.totals;
  const rows = (m.rows as any[]).filter(r => (issuer === "all" || r.issuer === issuer) && (!onlyLive || r.has_dex_market));
  const sorted = [...rows].sort((a, b) => sort === "gap" ? Math.abs(b.premium_pct ?? -1) - Math.abs(a.premium_pct ?? -1)
    : sort === "volume" ? b.volume_24h_usd - a.volume_24h_usd : b.liquidity_usd - a.liquidity_usd);
  const shown = all ? sorted : sorted.slice(0, 15);
  const gaps = (m.rows as any[]).filter(r => r.premium_pct != null && r.liquidity_usd >= 50000).slice(0, 14);
  const maxGap = Math.max(1, ...gaps.map(r => Math.abs(r.premium_pct)));
  const link = typeof window !== "undefined" ? `${window.location.origin}/stocks?${net === "solana" ? "net=solana&" : ""}step=market` : "";
  const day = m.as_of ? new Date(m.as_of).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "";
  const summary = [`Tokenized stocks on ${where}, ${day}:`, "", ...m.insights.filter((i: any) => i.id !== "controls").slice(0, 4).map((i: any) => `• ${i.title}`), "", link].join("\n");
  const copy = async (text: string, label: string) => {
    try { await navigator.clipboard.writeText(text); setCopied(label); } catch { setCopied("Copy blocked by the browser."); }
    window.setTimeout(() => setCopied(""), 2600);
  };
  const cov = m.coverage;

  return (
    <section id="market" className="st-section st-market">
      <header className="st-head">
        <div>
          <span className="rv-label">Market · {where}</span>
          <h2 className="st-h2">The stock market on {where}, read on chain</h2>
          <p className="st-market-meta">
            <span className="st-live-dot" data-on={!!m.us_market_open}><i aria-hidden="true" />{m.us_market_open ? "US market open" : "US market closed"}</span>
            <span>Updated {fmtTime(m.as_of)}</span>
          </p>
        </div>
        <span className="st-plan-actions">
          <button type="button" className="hm-btn-ghost" onClick={() => copy(summary, "Summary copied")}>Copy summary</button>
          <a className="hm-btn" href={`https://x.com/intent/post?text=${encodeURIComponent(summary)}`} target="_blank" rel="noopener noreferrer">Post on X</a>
        </span>
      </header>
      {copied && <p className="st-copied" role="status">{copied}</p>}

      <div className="hm-stats">
        <Fig label="DEX liquidity" value={fmtUsd(t.liquidity_usd)} hint={`${t.with_market} of ${t.tokens} tokens have a pool`} />
        <Fig label="Traded · 24h" value={fmtUsd(t.volume_24h_usd)} hint="on DEXs" />
        <Fig label="Median gap to fair value" value={t.median_abs_premium_pct != null ? `${t.median_abs_premium_pct.toFixed(2)}%` : "—"} hint={`${t.priced} liquid tokens`} />
        <Fig label={m.issuers.length > 1 ? "Issuers" : "Stocks"} value={m.issuers.length > 1 ? m.issuers.length : t.stocks} hint={m.issuers.map((i: any) => i.name).join(" · ")} />
      </div>

      <div className="st-split">
        <div className="hm-card rv-panel">
          <div className="rv-panel-head"><span className="rv-label">What the data says</span></div>
          <ol className="st-insights">
            {m.insights.map((i: any, n: number) => (
              <li key={i.id} data-tone={i.tone} style={{ ["--i" as any]: n }}>
                <div><b>{i.title}</b><span>{i.body}</span></div>
                <button type="button" className="st-copy" onClick={() => copy(`${i.title} ${i.body}\n${link}`, "Insight copied")} aria-label={`Copy: ${i.title}`}>Copy</button>
              </li>
            ))}
          </ol>
        </div>
        <aside className="st-side">
          {m.issuers.length > 1 && (
            <div className="hm-card rv-panel">
              <div className="rv-panel-head"><span className="rv-label">Liquidity by issuer</span></div>
              <div className="st-issuer-bar" role="img" aria-label={m.issuers.map((i: any) => `${i.name} ${i.share_pct.toFixed(1)}%`).join(", ")}>
                {m.issuers.map((i: any) => <i key={i.key} data-issuer={i.key} style={{ width: `${Math.max(i.share_pct, 1)}%` }} />)}
              </div>
              <ul className="st-issuer-legend">
                {m.issuers.map((i: any) => (
                  <li key={i.key}><i data-issuer={i.key} aria-hidden="true" /><span>{i.name}</span><b>{i.share_pct.toFixed(1)}%</b>
                    <em>{i.with_market} of {i.tokens} tokens with a pool · {fmtUsd(i.liquidity_usd)}</em></li>
                ))}
              </ul>
            </div>
          )}
          {gaps.length > 0 && (
            <div className="hm-card rv-panel">
              <div className="rv-panel-head"><span className="rv-label">Gap to fair value</span><span className="rv-hint">pools over $50K</span></div>
              <ul className="st-gaps">
                {gaps.map(r => (
                  <li key={r.symbol}>
                    <button type="button" onClick={() => onResearch(r.ticker)}>{r.symbol}</button>
                    <span className="st-gap-track" aria-hidden="true">
                      <i data-dir={r.premium_pct >= 0 ? "up" : "down"}
                        style={{ width: `${(50 * Math.abs(r.premium_pct)) / maxGap}%`, ...(r.premium_pct >= 0 ? { left: "50%" } : { right: "50%" }) }} />
                    </span>
                    <GapTag v={r.premium_pct} short />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </aside>
      </div>

      <div className="hm-card st-list st-mtable">
        <div className="st-mtools">
          {m.issuers.length > 1 && (
            <Segmented label="Issuer" v={issuer} opts={["all", ...m.issuers.map((i: any) => i.key)]}
              names={{ all: "All", ...Object.fromEntries(m.issuers.map((i: any) => [i.key, i.name])) }} on={v => { setIssuer(v); setAll(false); }} />
          )}
          <Segmented label="Sort by" v={sort} opts={Object.keys(SORTS)} names={SORTS} on={v => setSort(v as keyof typeof SORTS)} />
          <label className="st-toggle"><input type="checkbox" checked={onlyLive} onChange={e => { setOnlyLive(e.target.checked); setAll(false); }} />Only tokens with a pool</label>
        </div>
        <div className="hm-row st-mrow hm-head" aria-hidden="true"><span>Token</span><span>Liquidity</span><span className="hm-hide-sm">24h volume</span><span>DEX price</span><span className="hm-hide-sm">Fair value</span><span>Gap</span></div>
        {shown.map((r: any, i: number) => (
          <button key={r.mint || r.symbol} type="button" className="hm-row st-mrow" style={{ ["--i" as any]: i }} onClick={() => onResearch(r.ticker)}>
            <span className="hm-asset">
              {r.icon_url ? <img src={r.icon_url} alt="" width={32} height={32} loading="lazy" draggable={false} className="st-icon" /> : <span className="st-icon" />}
              <span className="hm-asset-text">
                <span className="hm-asset-name">{r.symbol}</span>
                <span className="st-row-sub">{m.issuers.length > 1 ? `${r.issuer_name} · ` : ""}{r.name}</span>
              </span>
            </span>
            <span className="hm-mono">{fmtUsd(r.liquidity_usd)}</span>
            <span className="hm-mono hm-hide-sm">{fmtUsd(r.volume_24h_usd)}</span>
            <span className="hm-mono">{r.dex_price_usd != null ? `$${Number(r.dex_price_usd).toFixed(2)}` : "—"}</span>
            <span className="hm-mono hm-hide-sm">{r.fair_value_usd != null ? `$${Number(r.fair_value_usd).toFixed(2)}` : "—"}</span>
            <span>{r.premium_pct != null ? <GapTag v={r.premium_pct} short /> : <span className="st-dim">—</span>}</span>
          </button>
        ))}
        {!shown.length && <p className="st-fine st-pad">No tokens match.</p>}
        {sorted.length > 15 && !all && (
          <div className="hm-foot"><span>Top 15 of {sorted.length}</span>
            <button type="button" className="hm-btn-ghost" onClick={() => setAll(true)}>Show all {sorted.length}</button></div>
        )}
      </div>
      <p className="st-fine">
        {m.method.fair_value} {m.method.premium} Sources: {m.method.sources.join(" · ")}.
        {cov && !cov.complete ? ` On-chain prices cover the ${cov.with_onchain_data} most active of ${cov.active_tokens} traded tokens; the rest show no pool.` : ""}
        {cov?.token_lists && Object.values(cov.token_lists).some((v: any) => v !== "live") ? ` Token list: CoinGecko, ${Object.values(cov.token_lists).find((v: any) => v !== "live")} copy (the live list was busy).` : ""}
        {" "}Not investment advice.
      </p>
    </section>
  );
}

/** One stock on Solana: the token Autopsy holds, how closely it tracked the stock, where it trades, and what its issuer controls. */
function OnSolana({ s, ticker }: { s: any; ticker: string }) {
  const held = s.tokens.find((t: any) => t.symbol === s.held) || s.tokens[0];
  if (!held) return null;
  const tr = s.tracking || {};
  const c = held.controls || {};
  const pend = c.pending_multiplier;
  return (
    <div className="st-sheet-block">
      <span className="rv-label">On Solana · {held.symbol}</span>
      <dl className="st-onchain">
        <div><dt>DEX liquidity</dt><dd data-depth={held.depth}>{held.has_dex_market ? <>{fmtUsd(held.liquidity_usd)} <em>{held.depth === "deep" ? "deep" : "thin"}</em></> : "No real pool"}</dd></div>
        <div><dt>Gap to fair value</dt><dd>{held.premium_pct != null ? <GapTag v={held.premium_pct} short /> : "—"}{held.fair_value_usd ? <em>fair ${Number(held.fair_value_usd).toFixed(2)}</em> : null}</dd></div>
        <div><dt>Tracking{tr.available ? ` · ${tr.days} closes` : ""}</dt><dd>{tr.available ? <>{tr.mean_abs_dev_pct.toFixed(2)}% <em>average gap</em></> : "—"}</dd></div>
        <div><dt>Multiplier</dt><dd>{Number(held.multiplier || 1).toFixed(4)} <em>shares per token</em></dd></div>
      </dl>
      {tr.available && (
        <>
          <LineChart series={tr.series} keys={["token", "fair"]} colors={["#c3b1ff", "#8a8f80"]} names={[held.symbol, `${ticker} × multiplier`]} height={130}
            format={(v: number) => `$${v.toFixed(2)}`} />
          <p className="st-fine">
            At each of the last {tr.days} US closes, {held.symbol} sat a median {tr.median_abs_dev_pct.toFixed(2)}% from {ticker} × multiplier. The widest gap
            was {tr.worst_dev_pct > 0 ? "+" : "−"}{Math.abs(tr.worst_dev_pct).toFixed(2)}% on {new Date(tr.worst_at * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric" })}. {tr.method}
          </p>
        </>
      )}
      {s.tokens.length > 1 && (
        <ul className="st-issuer-rows">
          {s.tokens.map((t: any) => (
            <li key={t.mint} data-held={t.symbol === s.held}>
              <b>{t.symbol}</b><span>{t.issuer_name}{t.symbol === s.held ? " · held" : ""}</span>
              <em>{t.has_dex_market ? fmtUsd(t.liquidity_usd) : "no pool"}</em>
              {t.premium_pct != null ? <GapTag v={t.premium_pct} short /> : <span className="st-dim">—</span>}
            </li>
          ))}
        </ul>
      )}
      {s.pools?.length > 0 && (
        <ul className="st-pools">
          {s.pools.slice(0, 4).map((p: any) => <li key={p.address}><b>{p.dex}</b><span>{p.pair}</span><em>{fmtUsd(p.liquidity_usd)}</em></li>)}
        </ul>
      )}
      <ul className="st-controls" aria-label="What the issuer controls">
        <li>{c.token_program || "Token-2022"}</li>
        {c.pausable && <li data-warn="true">Issuer can pause transfers</li>}
        {c.permanent_delegate && <li data-warn="true">Permanent delegate can move tokens</li>}
        {c.mint_authority && <li>Issuer mints and burns</li>}
        {pend && <li>Multiplier → {Number(pend.multiplier).toFixed(4)} on {String(pend.effective_at).slice(0, 10)}</li>}
      </ul>
      <p className="st-fine">
        Fair value = {ticker} × the mint&apos;s multiplier, read on chain. Liquidity and pools: CoinGecko on-chain data.{" "}
        <a href={held.solscan} target="_blank" rel="noopener noreferrer">Solscan ↗</a> · <a href={`https://jup.ag/swap/USDC-${held.mint}`} target="_blank" rel="noopener noreferrer">Jupiter ↗</a>
      </p>
    </div>
  );
}
