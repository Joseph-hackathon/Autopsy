"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { fmtUsd } from "@/components/v3/ui";
import { CountUp, Glide } from "./Motion";

/* ------------------------------------------------------------------ */
/* Shared pieces                                                       */
/* ------------------------------------------------------------------ */

export type Project = {
  symbol: string; name: string; score: number; reason: string; velocity: string; halfLife: string;
  sustainability: string; trend: number[]; icon: string; drawdown: string; summary: string;
};

/** Risk bands used everywhere on the home page. */
export const band = (s: number) =>
  s >= 90 ? { key: "failed", label: "Failed" } : s >= 60 ? { key: "risk", label: "At risk" } : s >= 40 ? { key: "watch", label: "Watch" } : { key: "healthy", label: "Healthy" };

export function ScoreBar({ score }: { score: number }) {
  const b = band(score);
  return (
    <div className="hm-score" data-band={b.key}>
      <span className="hm-score-num">{Math.round(score)}</span>
      <span className="hm-score-track"><span style={{ width: `${Math.max(3, Math.min(100, score))}%` }} /></span>
    </div>
  );
}

export function Sparkline({ values }: { values: number[] }) {
  const w = 72, h = 24, min = Math.min(...values, -100), max = Math.max(...values, 30);
  const pts = values.map((v, i) => [(i / (values.length - 1)) * w, h - ((v - min) / (max - min || 1)) * h]);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
  const up = values[values.length - 1] >= values[0];
  return (
    <svg className="hm-spark" data-up={up} width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden="true">
      <path d={`${d} L${w},${h} L0,${h} Z`} className="hm-spark-fill" />
      <path d={d} className="hm-spark-line" />
      <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r="2" className="hm-spark-dot" />
    </svg>
  );
}

const Chevron = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
);

/* ------------------------------------------------------------------ */
/* Stats strip                                                         */
/* ------------------------------------------------------------------ */

export function StatsStrip({ overview, cases, onOpen, ready = true }: { overview: any; cases: Record<string, any>; onOpen: (tab: string) => void; ready?: boolean }) {
  if (!ready) {
    return (
      <div className="hm-stats" aria-busy="true">
        {["Monitored assets", "Value destroyed · 90d", "Critical failures", "Network status"].map(l => (
          <div key={l} className="hm-stat hm-stat-static"><span className="hm-stat-label">{l}</span><span className="hm-skel hm-skel-num" /></div>
        ))}
      </div>
    );
  }
  const failures = Object.values(cases).filter((c: any) => /SHUTDOWN|FAILED/.test(c.verdict)).length;
  const items = [
    { k: "monitor", label: "Monitored assets", short: "Monitored", value: String(overview?.counts?.watched_assets ?? 0) },
    { k: "recent", label: "Value destroyed · 90d", short: "Lost · 90d", value: overview?.counts?.value_destroyed_90d_usd ? fmtUsd(overview.counts.value_destroyed_90d_usd) : "$0",
      hint: overview?.counts?.value_destroyed_assets ? `across ${overview.counts.value_destroyed_assets} investigated assets` : undefined },
    { k: "explorer", label: "Critical failures", short: "Failures", value: String(failures) },
  ];
  return (
    <div className="hm-stats">
      {items.map(it => (
        <button key={it.k} type="button" className="hm-stat" onClick={() => onOpen(it.k)} title={it.hint}>
          <span className="hm-stat-label"><span className="hm-long">{it.label}</span><span className="hm-short" aria-hidden="true">{it.short}</span></span>
          <span className="hm-stat-value"><CountUp value={it.value} /></span>
        </button>
      ))}
      <div className="hm-stat hm-stat-static hm-stat-status">
        <span className="hm-stat-label">Network status</span>
        <span className="hm-stat-value hm-status" data-on={!!overview}>
          <i aria-hidden="true" />{overview ? "Active" : "Offline"}
        </span>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Section tabs (segmented control)                                    */
/* ------------------------------------------------------------------ */

export function SectionTabs({ tabs, active, onChange }: { tabs: { k: string; label: string; count?: number }[]; active: string; onChange: (k: string) => void }) {
  const bar = useRef<HTMLDivElement>(null);
  // whichever way a section was chosen (tab, island sheet, link), keep it in view in a bar that scrolls sideways
  useEffect(() => {
    const el = bar.current;
    const btn = el?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (el && btn && el.scrollWidth > el.clientWidth) el.scrollTo({ left: btn.offsetLeft - (el.clientWidth - btn.offsetWidth) / 2, behavior: "smooth" });
  }, [active]);
  // when the tabs are pinned under the header, a new section starts at its top, not halfway down
  const pick = (k: string, btn?: HTMLElement) => {
    const el = bar.current;
    // keep the chosen tab in view inside a bar that scrolls sideways on small screens
    if (el && btn && el.scrollWidth > el.clientWidth) el.scrollTo({ left: btn.offsetLeft - (el.clientWidth - btn.offsetWidth) / 2, behavior: "smooth" });
    // the nearest earlier block that sits in the page flow (skip floating launchers and hidden parts)
    let prev = el?.previousElementSibling as HTMLElement | null;
    while (prev && (getComputedStyle(prev).position === "fixed" || getComputedStyle(prev).display === "none")) prev = prev.previousElementSibling as HTMLElement | null;
    const pinned = el && prev && el.getBoundingClientRect().top < prev.getBoundingClientRect().bottom;
    onChange(k);
    if (el && prev && pinned) {
      const gap = parseFloat(getComputedStyle(el).marginTop) || 24;
      const y = window.scrollY + prev.getBoundingClientRect().bottom + gap - parseFloat(getComputedStyle(el).top || "0");
      window.scrollTo({ top: Math.max(0, y), behavior: "smooth" });
    }
  };
  return (
    <div ref={bar} className="hm-tabs" role="tablist" aria-label="Sections">
      <Glide />
      {tabs.map(t => (
        <button key={t.k} role="tab" aria-selected={active === t.k} className="hm-tab" onClick={e => pick(t.k, e.currentTarget)}>
          {t.label}{t.count !== undefined && <span className="hm-tab-count">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Explorer                                                            */
/* ------------------------------------------------------------------ */

const FILTERS = [
  { k: "all", label: "All" },
  { k: "failed", label: "Failed" },
  { k: "risk", label: "At risk" },
  { k: "watch", label: "Watch" },
  { k: "healthy", label: "Healthy" },
];
const SORTS = [
  { k: "score-desc", label: "Highest risk" },
  { k: "score-asc", label: "Lowest risk" },
  { k: "drawdown", label: "Deepest drawdown" },
  { k: "name", label: "Name" },
];
const PAGE = 10;

export function Explorer({ projects, cases, onOpen, ready = true }: { projects: Project[]; cases: Record<string, any>; onOpen: (symbol: string) => void; ready?: boolean }) {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const [sort, setSort] = useState("score-desc");
  // phones show a shorter first page, so the list never becomes a long scroll
  const [page, setPage] = useState(PAGE);
  const [shown, setShown] = useState(PAGE);
  useEffect(() => {
    if (!window.matchMedia("(max-width: 599px)").matches) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the first page size depends on the screen
    setPage(6); setShown(6);
  }, []);

  const rows = useMemo(() => {
    const scoreOf = (p: Project) => cases[p.symbol]?.score ?? p.score;
    const needle = q.trim().toLowerCase();
    const list = projects
      .filter(p => !needle || p.name.toLowerCase().includes(needle) || p.symbol.toLowerCase().includes(needle) || p.reason.toLowerCase().includes(needle))
      .filter(p => filter === "all" || band(scoreOf(p)).key === filter);
    const dd = (p: Project) => parseFloat(p.drawdown) || 0;
    list.sort((a, b) =>
      sort === "score-asc" ? scoreOf(a) - scoreOf(b)
        : sort === "drawdown" ? dd(a) - dd(b)
          : sort === "name" ? a.name.localeCompare(b.name)
            : scoreOf(b) - scoreOf(a));
    return list.map(p => ({ p, score: scoreOf(p), live: cases[p.symbol] }));
  }, [projects, cases, q, filter, sort]);

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: projects.length, failed: 0, risk: 0, watch: 0, healthy: 0 };
    projects.forEach(p => { c[band(cases[p.symbol]?.score ?? p.score).key]++; });
    return c;
  }, [projects, cases]);

  return (
    <section className="hm-card">
      <div className="hm-toolbar">
        <label className="hm-find">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
          <input value={q} onChange={e => { setQ(e.target.value); setShown(page); }} placeholder="Filter cases" aria-label="Filter cases by name, ticker or cause" />
        </label>
        <div className="hm-chips" role="radiogroup" aria-label="Risk band">
          {FILTERS.map(f => (
            <button key={f.k} type="button" role="radio" aria-checked={filter === f.k} className="hm-chip" data-band={f.k}
              onClick={() => { setFilter(f.k); setShown(page); }}>
              {f.k !== "all" && <i aria-hidden="true" />}{f.label}<span>{counts[f.k]}</span>
            </button>
          ))}
        </div>
        <label className="hm-sort">
          <span className="sr-only">Sort</span>
          <select value={sort} onChange={e => setSort(e.target.value)}>
            {SORTS.map(s => <option key={s.k} value={s.k}>{s.label}</option>)}
          </select>
        </label>
      </div>

      <div className="hm-list" role="list">
        <div className="hm-row hm-head" aria-hidden="true">
          <span>Asset</span><span>Death score</span><span className="hm-hide-sm">Drawdown</span><span className="hm-hide-md">Trend</span>
          <span className="hm-hide-lg">Velocity</span><span className="hm-hide-lg">Half-life</span><span className="hm-hide-lg">Sustainability</span><span />
        </div>
        {!ready && Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="hm-row hm-row-skel" aria-hidden="true">
            <span className="hm-asset"><span className="hm-skel hm-skel-dot" /><span className="hm-asset-text"><span className="hm-skel hm-skel-line" /><span className="hm-skel hm-skel-line hm-skel-short" /></span></span>
            <span className="hm-skel hm-skel-line" />
          </div>
        ))}
        {ready && rows.slice(0, shown).map(({ p, score, live }, i) => (
          <button key={p.symbol} type="button" role="listitem" className="hm-row" style={{ ["--i" as any]: i % 10 }} onClick={() => onOpen(p.symbol)} title={p.summary}>
            <span className="hm-asset">
              <img src={p.icon} alt="" width={36} height={36} loading="lazy" draggable={false} />
              <span className="hm-asset-text">
                <span className="hm-asset-name">{p.name} <em>{p.symbol}</em></span>
                <span className="hm-asset-sub" data-band={band(score).key}>{p.reason.toLowerCase()}<span className="hm-src">{live ? ` · live ${String(live.created_at).slice(0, 10)}` : " · reference"}</span></span>
              </span>
            </span>
            <ScoreBar score={score} />
            <span className="hm-num hm-neg hm-hide-sm">{p.drawdown}</span>
            <span className="hm-hide-md"><Sparkline values={p.trend} /></span>
            <span className="hm-meta hm-hide-lg" data-tone={/Accel|Terminal/.test(p.velocity) ? "bad" : /Decel/.test(p.velocity) ? "good" : ""}>{p.velocity}</span>
            <span className="hm-meta hm-hide-lg">{p.halfLife}</span>
            <span className="hm-meta hm-mono hm-hide-lg">{p.sustainability}</span>
            <span className="hm-go"><span className="hm-go-label">Open</span><Chevron /></span>
          </button>
        ))}
        {ready && rows.length === 0 && <p className="hm-empty">No cases match. <button type="button" onClick={() => { setQ(""); setFilter("all"); }}>Clear filters</button></p>}
      </div>

      <div className="hm-foot">
        <span>{Math.min(shown, rows.length)} of {rows.length} cases · data from CoinMarketCap</span>
        {shown < rows.length && <button type="button" className="hm-btn-ghost" onClick={() => setShown(s => s + page)}>Show more</button>}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Recent investigations                                               */
/* ------------------------------------------------------------------ */

export function Recent({ items, onOpen }: { items: any[]; onOpen: (symbol: string) => void }) {
  if (!items.length) return <section className="hm-card hm-blank"><p>No investigations yet.</p><span>Pick a case in the Explorer or enter a ticker above.</span></section>;
  return (
    <section className="hm-card">
      <div className="hm-list" role="list">
        <div className="hm-row hm-row-recent hm-head" aria-hidden="true"><span>Asset</span><span>Death score</span><span className="hm-hide-sm">Verdict</span><span className="hm-hide-sm">When (UTC)</span><span /></div>
        {items.map((r: any) => (
          <button key={r.symbol + r.created_at} type="button" role="listitem" className="hm-row hm-row-recent" onClick={() => onOpen(r.symbol)}>
            <span className="hm-asset"><span className="hm-ticker">{r.symbol}</span></span>
            <ScoreBar score={r.score} />
            <span className="hm-meta hm-hide-sm">{String(r.verdict || "").toLowerCase()}</span>
            <span className="hm-meta hm-mono hm-hide-sm">{String(r.created_at).replace("T", " ").slice(0, 16)}</span>
            <span className="hm-go"><span className="hm-go-label">Open</span><Chevron /></span>
          </button>
        ))}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Loading and error                                                   */
/* ------------------------------------------------------------------ */

const STEPS = ["Finding the asset", "Reading market data", "Checking liquidity and holders", "Scoring vital signs", "Assembling the evidence"];

export function Investigating({ symbol }: { symbol: string }) {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => setStep(s => Math.min(s + 1, STEPS.length - 1)), 2400);
    return () => window.clearInterval(id);
  }, []);
  return (
    <section className="hm-loading" aria-live="polite" aria-busy="true">
      <img src="/autopsy-mark.png" alt="Autopsy" className="hm-loading-mark" draggable={false} />
      <p className="hm-loading-title">Examining {symbol.toUpperCase()}</p>
      <p key={step} className="hm-loading-step">{STEPS[step]}</p>
      <span className="hm-loading-bar" aria-hidden="true"><i /></span>
    </section>
  );
}

export function Failed({ message, onRetry, onBack }: { message: string; onRetry: () => void; onBack: () => void }) {
  return (
    <section className="hm-card hm-error" role="alert">
      <p className="hm-error-title">The investigation did not complete</p>
      <p className="hm-error-msg">{message}</p>
      <div className="hm-error-actions">
        <button type="button" className="hm-btn" onClick={onRetry}>Try again</button>
        <button type="button" className="hm-btn-ghost" onClick={onBack}>Back to cases</button>
      </div>
    </section>
  );
}
