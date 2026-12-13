"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";

import Link from "next/link";
import React from "react";

/* ---------- Provenance ---------- */
export const STATUS_STYLE: Record<string, { label: string; color: string; tip: string }> = {
  LIVE_DATA: { label: "Live", color: "var(--color-accent)", tip: "Retrieved from a live source in this request" },
  ONCHAIN_VERIFIED: { label: "On-chain", color: "var(--color-accent)", tip: "Backed by a contract-level or on-chain source" },
  HISTORICAL_DATA: { label: "Stored history", color: "var(--color-text-secondary)", tip: "From Autopsy's stored snapshots" },
  CURATED_RECORD: { label: "Curated record", color: "var(--color-text-secondary)", tip: "Hand-maintained, source-linked record" },
  ESTIMATED: { label: "Estimate", color: "var(--color-text-muted)", tip: "Derived estimate; never used in scores" },
  SIMULATED_DATA: { label: "Simulated", color: "var(--color-destructive)", tip: "Demo values; never used in scores" },
  DATA_UNAVAILABLE: { label: "Unavailable", color: "var(--color-text-faint)", tip: "Source unreachable or has no data" },
  INSUFFICIENT_HISTORY: { label: "Needs history", color: "var(--color-text-faint)", tip: "Not enough stored snapshots yet" },
};

export function StatusBadge({ status }: { status?: string | null }) {
  const s = STATUS_STYLE[status || "DATA_UNAVAILABLE"] || STATUS_STYLE.DATA_UNAVAILABLE;
  return (
    <span title={s.tip} className="inline-flex items-center gap-1.5 text-xs whitespace-nowrap" style={{ color: "var(--color-text-muted)" }}>
      <span className="dot" style={{ background: s.color }} />{s.label}
    </span>
  );
}


/* ---------- Product switch: one control, a thumb that slides between the two products ---------- */
export function ProductSwitch({ active }: { active: "crypto" | "stocks" }) {
  const [pos, setPos] = useState<"crypto" | "stocks">(active);
  useEffect(() => {
    const prev = sessionStorage.getItem("autopsy-product") as "crypto" | "stocks" | null;
    sessionStorage.setItem("autopsy-product", active);
    if (prev && prev !== active) {
      // arriving from the other product: start where the thumb was, then glide over
      // eslint-disable-next-line react-hooks/set-state-in-effect -- one-off entry animation
      setPos(prev);
      const id = window.setTimeout(() => setPos(active), 40);
      // whatever happens, the thumb ends on the page we are on
      return () => { window.clearTimeout(id); setPos(active); };
    }
  }, [active]);
  const item = (k: "crypto" | "stocks", href: string, long: string, short: string) => (
    <Link href={href} className="ps-item" aria-current={active === k ? "page" : undefined} data-on={pos === k} onClick={() => setPos(k)}>
      <span className="hidden md:inline">{long}</span><span className="md:hidden">{short}</span>
    </Link>
  );
  return (
    <nav className="ps" aria-label="Products">
      <span className="ps-thumb" data-pos={pos} aria-hidden="true" />
      {item("crypto", "/", "Crypto Autopsy", "Crypto")}
      {item("stocks", "/stocks", "Stock Autopsy", "Stocks")}
    </nav>
  );
}

/* ---------- Layout ---------- */
export function SiteHeader({ active, right }: { active: "crypto" | "stocks"; right?: React.ReactNode }) {
  return (
    <header className="site-hdr bg-transparent p-4 sticky top-0 z-50 backdrop-blur-md border-b border-[#333333]">
      <div className="max-w-[1400px] mx-auto flex items-center justify-between relative">
        <Link href="/" className="site-logo flex items-center hover:opacity-80 transition-opacity" aria-label="Autopsy home">
          <img src="/autopsy-mark.png" alt="" width={633} height={192} className="site-logo-img" />
        </Link>
        <div className="flex items-center">
          <div className="ps-slot"><ProductSwitch active={active} /></div>
          {right}
        </div>
      </div>
    </header>
  );
}

/**
 * Footer for the product home pages only. One line, the note a reader needs before acting on anything here.
 * The brand is already in the header, so it is not repeated.
 */
export function SiteFooter({ product, network = "base" }: { product: "crypto" | "stocks"; network?: "base" | "solana" }) {
  return (
    <footer className="site-foot">
      <p>
        {product === "crypto"
          ? "Market data from CoinMarketCap. Forensic analysis, not investment advice."
          : network === "solana"
            ? "Tokenized stocks on Solana (xStocks, Ondo), for eligible persons outside the US. Market data from CoinGecko. Not investment advice."
            : "Tokenized stocks on Base, for eligible persons outside the US. Not investment advice."}
      </p>
    </footer>
  );
}

/** Explanation on demand: a small "i" that reveals its text on hover or keyboard focus. */
export function Info({ text, label = "More information" }: { text?: React.ReactNode; label?: string }) {
  if (!text) return null;
  return (
    <span className="tip" tabIndex={0} aria-label={label}>
      <span className="tip-i" aria-hidden="true">i</span>
      <span role="tooltip" className="tip-body">{text}</span>
    </span>
  );
}

export function SectionHead({ eyebrow, title, sub, right }: { eyebrow: string; title?: React.ReactNode; sub?: React.ReactNode; right?: React.ReactNode }) {
  return (
    <div className="mb-5 sh" data-has-right={!!right}>
      <div className="sh-eye flex flex-wrap items-center justify-between gap-3 border-b border-[#333333] pb-4 mb-6">
        <h3 className="text-lg font-blender text-white tracking-widest flex items-center gap-3 uppercase">
          <svg className="w-5 h-5 text-[var(--color-winter-green)]" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>
          {eyebrow}
          {!title && <Info text={sub} />}
        </h3>
      </div>
      {title && <div className="sh-title text-xl font-black text-white flex items-center gap-2">{title}<Info text={sub} /></div>}
      {right && <div className="sh-right">{right}</div>}
    </div>
  );
}

export function Panel({ title, right, children, className = "" }: { title: string; right?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <div className={`card-quiet ${className}`}>
      <div className="flex items-center justify-between gap-3 mb-5">
        <h3 className="text-sm font-medium">{title}</h3>
        {right}
      </div>
      {children}
    </div>
  );
}

export function Stat({ label, value, sub, tone }: { label: string; value: React.ReactNode; sub?: React.ReactNode; tone?: "bad" | "warn" | "good" }) {
  return (
    <div className="stat">
      <div className="label">{label}</div>
      <div className={`stat-value ${tone === "bad" ? "neg" : tone === "good" ? "pos" : ""}`}>{value}</div>
      {sub && <div className="text-xs muted mt-0.5">{sub}</div>}
    </div>
  );
}

/** Turns a technical "why not" into one plain sentence a reader understands. */
function explain(reason?: string | null): { title: string; text: string } {
  const r = String(reason || "");
  if (/CMC_API_KEY|Pro endpoints/i.test(r))
    return { title: "Waiting for CoinMarketCap Pro", text: "This view uses CoinMarketCap Pro data. It appears as soon as the API key is connected." };
  if (/contract address|native coin|unmapped platform/i.test(r))
    return { title: "No token pools to measure", text: "This is a native chain coin, so there are no DEX pools for liquidity analysis." };
  if (/history|snapshot/i.test(r))
    return { title: "Building history", text: "Autopsy needs a few more snapshots of this asset before it can chart change over time." };
  return { title: "Not available for this asset", text: r || "The source returned no data." };
}

export function Unavailable({ reason, children }: { reason?: string | null; children?: React.ReactNode }) {
  const e = explain(reason);
  return (
    <div className="empty-state">
      <span className="empty-dot" aria-hidden="true" />
      <p className="empty-title">{e.title}</p>
      <p className="empty-text">{e.text}</p>
      {children}
    </div>
  );
}

export function Note({ children }: { children: React.ReactNode }) {
  if (!children) return null;
  return (
    <div className="mt-4">
      <span className="tip tip-note" tabIndex={0} aria-label="Method note">
        <span className="tip-i" aria-hidden="true">i</span><span className="tip-note-label">Method</span>
        <span role="tooltip" className="tip-body">{children}</span>
      </span>
    </div>
  );
}

/* ---------- Severity ---------- */
export const sevClass = (s?: number | null) => (s === null || s === undefined ? "" : s >= 70 ? "sev-high" : s < 40 ? "sev-low" : "");
export const sevBg = (s?: number | null) => (s === null || s === undefined ? "" : s >= 70 ? "bg-sev-high" : s < 40 ? "bg-sev-low" : "bg-sev-mid");

/* ---------- Formatting ---------- */
export const fmtUsd = (v?: number | null) => {
  if (v === null || v === undefined || isNaN(v)) return "—";
  const a = Math.abs(v);
  if (a >= 1e12) return `$${(v / 1e12).toFixed(2)}T`;
  if (a >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `$${(v / 1e6).toFixed(2)}M`;
  if (a >= 1e3) return `$${(v / 1e3).toFixed(1)}K`;
  if (a >= 1) return `$${v.toFixed(2)}`;
  if (a === 0) return "$0";
  return `$${v.toPrecision(3)}`;
};

export const fmtPct = (v?: number | null, digits = 1) =>
  v === null || v === undefined || isNaN(v) ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(digits)}%`;

export const signClass = (v?: number | null) => (v === null || v === undefined ? "" : v < 0 ? "neg" : v > 0 ? "pos" : "");

export const fmtTime = (iso?: string | null) => (iso ? String(iso).replace("T", " ").slice(0, 16) + " UTC" : "—");

/* ---------- Chart ---------- */
/** Smooth, interactive line chart: monotone curves, soft fill, a line that draws in, and a crosshair that glides. */
function monotonePath(pts: [number, number][]) {
  const n = pts.length;
  if (n < 2) return "";
  const dx: number[] = [], m: number[] = [], t: number[] = new Array(n);
  for (let i = 0; i < n - 1; i++) { dx.push(pts[i + 1][0] - pts[i][0]); m.push((pts[i + 1][1] - pts[i][1]) / (dx[i] || 1)); }
  t[0] = m[0]; t[n - 1] = m[n - 2];
  for (let i = 1; i < n - 1; i++) t[i] = m[i - 1] * m[i] <= 0 ? 0 : (3 * (dx[i - 1] + dx[i])) / ((2 * dx[i] + dx[i - 1]) / m[i - 1] + (dx[i] + 2 * dx[i - 1]) / m[i]);
  let d = `M${pts[0][0].toFixed(2)},${pts[0][1].toFixed(2)}`;
  for (let i = 0; i < n - 1; i++) {
    const h = dx[i] / 3;
    d += ` C${(pts[i][0] + h).toFixed(2)},${(pts[i][1] + h * t[i]).toFixed(2)} ${(pts[i + 1][0] - h).toFixed(2)},${(pts[i + 1][1] - h * t[i + 1]).toFixed(2)} ${pts[i + 1][0].toFixed(2)},${pts[i + 1][1].toFixed(2)}`;
  }
  return d;
}

export function LineChart({ series, height = 140, keys, colors, names, format, baseline, intraday }: {
  series: any[]; height?: number; keys: string[]; colors: string[]; names?: string[]; format?: (v: number) => string;
  baseline?: number | null; intraday?: boolean;
}) {
  const wrap = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  const [hover, setHover] = useState<number | null>(null);
  // the chart takes the width it is given (never a guessed width that pushes its container wider)
  useLayoutEffect(() => {
    const el = wrap.current; if (!el) return;
    const fit = () => setW(Math.max(120, Math.floor(el.clientWidth)));
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const gid = useId().replace(/:/g, "");
  if (!series || series.length < 2) return <p className="text-xs faint">Not enough points to chart yet.</p>;

  const H = height, PT = 10, PB = 6, PL = 2, PR = 10;   // right padding keeps the latest point clear of the edge
  const vals = series.flatMap(r => keys.map(k => r[k])).filter((v): v is number => typeof v === "number")
    .concat(typeof baseline === "number" ? [baseline] : []);
  const min = Math.min(...vals), max = Math.max(...vals), pad = (max - min) * 0.08 || 1;
  const lo = min - pad, hi = max + pad;
  const x = (i: number) => PL + (i / (series.length - 1)) * Math.max(1, w - PL - PR);
  const y = (v: number) => PT + (1 - (v - lo) / (hi - lo)) * (H - PT - PB);
  const lines = keys.map(k => series.map((r, i) => (typeof r[k] === "number" ? [x(i), y(r[k])] as [number, number] : null)).filter(Boolean) as [number, number][]);
  const paths = lines.map(monotonePath);
  const fmt = format || ((v: number) => (Math.abs(v) >= 1000 ? v.toLocaleString(undefined, { maximumFractionDigits: 0 }) : v.toFixed(2)));
  const when = (r: any) => {
    const t = r?.t ?? r?.time ?? r?.date ?? r?.ts;
    if (t === undefined || t === null) return "";
    const d = typeof t === "number" ? new Date(t > 1e12 ? t : t * 1000) : new Date(t);
    if (isNaN(d.getTime())) return String(t);
    return intraday ? d.toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" })
      : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  };
  const onMove = (e: React.PointerEvent) => {
    const r = (e.currentTarget as SVGElement).getBoundingClientRect();
    const i = Math.round(((e.clientX - r.left) / r.width) * (series.length - 1));
    setHover(Math.max(0, Math.min(series.length - 1, i)));
  };
  const hi_ = hover !== null ? series[hover] : null;
  const hx = hover !== null ? x(hover) : 0;
  const tipLeft = Math.min(Math.max(hx, 70), w - 70);
  const last = lines[0]?.[lines[0].length - 1];

  return (
    <div ref={wrap} className="ch" style={{ height: H }}>
      {w > 0 && <svg width="100%" height={H} viewBox={`0 0 ${w} ${H}`} preserveAspectRatio="none" role="img" aria-label="Line chart" onPointerMove={onMove} onPointerLeave={() => setHover(null)} onPointerDown={onMove}
        onPointerUp={e => { if (e.pointerType !== "mouse") setHover(null); }} onPointerCancel={() => setHover(null)} style={{ touchAction: "pan-y" }}>
        <defs>
          <linearGradient id={`g${gid}`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={colors[0]} stopOpacity=".22" />
            <stop offset="100%" stopColor={colors[0]} stopOpacity="0" />
          </linearGradient>
        </defs>
        {typeof baseline === "number" && <line className="ch-base" x1={0} x2={w} y1={y(baseline)} y2={y(baseline)} />}
        {paths[0] && <path key={`a${series.length}${paths[0].length}`} className="ch-area" d={`${paths[0]} L${w},${H} L0,${H} Z`} fill={`url(#g${gid})`} />}
        {paths.map((d, i) => d && (
          <path key={`l${i}${series.length}${d.length}`} className="ch-line" d={d} fill="none" stroke={colors[i]} strokeWidth={i === 0 ? 2 : 1.5}
            strokeLinecap="round" strokeLinejoin="round" pathLength={1} style={{ animationDelay: `${i * 120}ms` }} />
        ))}
        <g className="ch-cursor" style={{ opacity: hover === null ? 0 : 1, transform: `translateX(${hx}px)` }}>
          <line x1={0} x2={0} y1={PT - 4} y2={H} />
          {keys.map((k, i) => hi_ && typeof hi_[k] === "number" && (
            <circle key={k} cx={0} cy={y(hi_[k])} r={4} fill={colors[i]} className="ch-dot" />
          ))}
        </g>
        {/* the latest value, marked so the end of the line is never lost at the edge */}
        {last && hover === null && <circle cx={last[0]} cy={last[1]} r={3.5} fill={colors[0]} className="ch-end" />}
      </svg>}
      {hi_ && (
        <div className="ch-tip" style={{ transform: `translateX(calc(${tipLeft}px - 50%))` }}>
          {when(hi_) && <span className="ch-tip-when">{when(hi_)}</span>}
          {keys.map((k, i) => typeof hi_[k] === "number" && (
            <span key={k} className="ch-tip-row"><i style={{ background: colors[i] }} />{names?.[i] && <em>{names[i]}</em>}<b>{fmt(hi_[k])}</b></span>
          ))}
        </div>
      )}
    </div>
  );
}

export function Legend({ items }: { items: [string, string][] }) {
  return (
    <div className="flex gap-5 text-xs muted mb-2">
      {items.map(([label, color]) => <span key={label} className="flex items-center gap-1.5"><span className="w-3 h-0.5 inline-block rounded" style={{ background: color }} />{label}</span>)}
    </div>
  );
}
