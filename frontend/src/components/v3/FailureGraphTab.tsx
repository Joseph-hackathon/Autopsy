"use client";

import { useEffect, useMemo, useState } from "react";
import { Info, Note, SectionHead, StatusBadge, fmtTime } from "./ui";

const REL: Record<string, { color: string; dash?: string; label: string }> = {
  observed: { color: "#a7d18e", label: "Observed" },
  correlated: { color: "rgba(240,235,220,.7)", label: "Correlated" },
  inferred: { color: "rgba(240,235,220,.45)", dash: "4 4", label: "Inferred" },
  confirmed: { color: "#ef7a6f", label: "Confirmed" },
};

export default function FailureGraphTab({ result }: { result: any }) {
  const graph = useMemo(() => result.failure_graph || { nodes: [], edges: [] }, [result]);
  const [selected, setSelected] = useState<string | null>(graph.nodes?.[0]?.id ?? null);
  const [rel, setRel] = useState("all");
  const [facet, setFacet] = useState("all"); // "cat:<category>" or "src:<source>"

  const categories: string[] = useMemo(() => Array.from(new Set(graph.nodes.map((n: any) => n.category))), [graph]);
  const sources: string[] = useMemo(() => Array.from(new Set(graph.nodes.map((n: any) => n.source).filter(Boolean))), [graph]);
  const visible = graph.nodes.filter((n: any) => (rel === "all" || n.relationship === rel)
    && (facet === "all" || facet === `cat:${n.category}` || facet === `src:${n.source}`));
  const visibleIds = new Set(visible.map((n: any) => n.id));

  // phones: time runs down the screen and each category is a column, so the whole graph fits the card
  // tablets: drawn at tablet width so labels keep their true size
  const [vertical, setVertical] = useState(false);
  const [tablet, setTablet] = useState(false);
  useEffect(() => {
    const phone = window.matchMedia("(max-width: 599px)"), tab = window.matchMedia("(max-width: 1023px)");
    const on = () => { setVertical(phone.matches); setTablet(!phone.matches && tab.matches); };
    on(); phone.addEventListener("change", on); tab.addEventListener("change", on);
    return () => { phone.removeEventListener("change", on); tab.removeEventListener("change", on); };
  }, []);
  const n = graph.nodes.length;
  const W = vertical ? 340 : tablet ? 700 : 1000, laneH = 70, padL = tablet ? 110 : 130, padR = tablet ? 40 : 60;
  const colW = vertical ? (W - 16) / Math.max(1, categories.length) : 0, rowH = 58, top = 44;
  const H = vertical ? top + Math.max(1, n) * rowH : Math.max(140, categories.length * laneH + 20);
  const pos: Record<string, { x: number; y: number }> = {};
  graph.nodes.forEach((nd: any, i: number) => {
    if (vertical) { pos[nd.id] = { x: 8 + colW * categories.indexOf(nd.category) + colW / 2, y: top + i * rowH + rowH / 2 - 8 }; return; }
    const span = W - padL - padR;
    pos[nd.id] = { x: padL + (n > 1 ? (i / (n - 1)) * span : span / 2), y: 20 + categories.indexOf(nd.category) * laneH + laneH / 2 - 6 };
  });
  const node = graph.nodes.find((n: any) => n.id === selected);
  const related = graph.edges.filter((e: any) => e.from === selected || e.to === selected);

  const exportJson = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify({ asset: result.token, ...graph }, null, 2)], { type: "application/json" }));
    a.download = `autopsy-evidence-${result.token}.json`;
    a.click();
  };

  return (
    <div className="v3 fade-in">
      <SectionHead eyebrow="Failure propagation" title="How the evidence connects"
        sub="Ordered by when each signal's observation window began. Time order and correlation are never presented as cause."
        right={
          <div className="flex flex-wrap items-center gap-2">
            {["all", ...Object.keys(REL)].map(r => (
              <button key={r} onClick={() => setRel(r)} className={`chip ${rel === r ? "chip-on" : ""}`}>{r === "all" ? "All" : REL[r].label}</button>
            ))}
            <select value={facet} onChange={e => setFacet(e.target.value)} className="input" style={{ width: "auto", padding: "5px 10px", fontSize: 12 }} aria-label="Filter by category or source">
              <option value="all">All categories & sources</option>
              <optgroup label="Category">{categories.map(c => <option key={c} value={`cat:${c}`}>{c}</option>)}</optgroup>
              <optgroup label="Source">{sources.map(c => <option key={c} value={`src:${c}`}>{c}</option>)}</optgroup>
            </select>
            <button onClick={exportJson} className="btn btn-ghost">Export ↓</button>
          </div>} />

      <div className="card-quiet fg-wrap" style={{ padding: "8px 0" }}>
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto block" role="img" aria-label="Evidence graph">
          {vertical ? categories.map((c, i) => (
            <g key={c}>
              {i > 0 && <line x1={8 + colW * i} x2={8 + colW * i} y1={top - 8} y2={H - 4} stroke="rgba(240,235,220,.06)" />}
              <text x={8 + colW * i + colW / 2} y={20} textAnchor="middle" fill="rgba(240,235,220,.5)" fontSize="11">{c.length > 11 ? c.slice(0, 10) + "…" : c}</text>
            </g>
          )) : categories.map((c, i) => (
            <g key={c}>
              {i > 0 && <line x1={24} x2={W - 24} y1={20 + i * laneH} y2={20 + i * laneH} stroke="rgba(240,235,220,.06)" />}
              <text x={24} y={20 + i * laneH + laneH / 2 - 2} fill="rgba(240,235,220,.45)" fontSize="12">{c}</text>
            </g>
          ))}
          {graph.edges.map((e: any, i: number) => {
            const a = pos[e.from], b = pos[e.to];
            if (!a || !b || !visibleIds.has(e.from) || !visibleIds.has(e.to)) return null;
            const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
            const on = selected && (e.from === selected || e.to === selected);
            const d = vertical ? `M${a.x},${a.y} C${a.x},${my} ${b.x},${my} ${b.x},${b.y}` : `M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}`;
            return <path key={i} d={d} fill="none" stroke={REL[e.relationship].color}
              strokeWidth={on ? 2 : 1} strokeOpacity={on ? 1 : .3} strokeDasharray={REL[e.relationship].dash} />;
          })}
          {visible.map((n: any) => {
            const p = pos[n.id], sel = n.id === selected;
            return (
              <g key={n.id} transform={`translate(${p.x},${p.y})`} onClick={() => setSelected(n.id)} className="cursor-pointer" role="button" aria-label={n.title}>
                {vertical && <circle r={22} fill="transparent" />}
                <circle r={sel ? 14 : 11} fill="#0e1310" stroke={REL[n.relationship].color} strokeWidth={sel ? 2.5 : 1.5} />
                <text textAnchor="middle" dy="4" fill="#f0ebdc" fontSize="10" fontWeight={500}>{n.id}</text>
              </g>
            );
          })}
        </svg>
      </div>

      {node && (
        <section className="mt-10 grid grid-cols-1 lg:grid-cols-3 gap-x-12 gap-y-6 fade-in" key={node.id}>
          <div className="lg:col-span-2">
            <div className="flex items-center gap-3 text-xs">
              <span className="mono muted">{node.id}</span>
              <span style={{ color: REL[node.relationship].color }}>{REL[node.relationship].label}</span>
              <StatusBadge status={node.status} />
            </div>
            <h3 className="h3 mt-2 flex items-center gap-2">{node.title}<Info text={node.method} label="How this was measured" /></h3>
            {node.detail && <p className="body mt-2">{node.detail}</p>}
            {related.length > 0 && (
              <div className="mt-6 space-y-1.5">
                {related.map((e: any, i: number) => {
                  const other = e.from === node.id ? e.to : e.from;
                  return <button key={i} onClick={() => setSelected(other)} className="block text-sm link text-left">
                    <span style={{ color: REL[e.relationship].color }}>{REL[e.relationship].label}</span> with {other} — {e.label} →</button>;
                })}
              </div>
            )}
          </div>
          <dl className="text-sm space-y-3">
            <Row k="Value" v={node.value === null || node.value === undefined ? "—" : `${typeof node.value === "number" ? node.value.toLocaleString() : String(node.value)} ${node.unit || ""}`} />
            {node.change_pct !== undefined && node.change_pct !== null && <Row k="Change vs baseline" v={`${node.change_pct}%`} />}
            <Row k="Window" v={`${node.window?.label || ""}${node.window?.start ? ` from ${String(node.window.start).slice(0, 10)}` : ""}`} />
            <Row k="Collected" v={fmtTime(node.collected_at)} />
            <Row k="API call" v={node.trace ? <span className="mono text-xs">{node.trace.provider} {node.trace.endpoint} · {node.trace.http_status ?? (node.trace.ok ? "ok" : "failed")} · {String(node.trace.at).slice(11, 19)} UTC</span> : "Derived by the Autopsy engine"} />
            <Row k="Source" v={node.source_url ? <a className="link" href={node.source_url} target="_blank" rel="noopener noreferrer">{node.source} ↗</a> : node.source} />
          </dl>
        </section>
      )}

      {graph.missing_evidence?.length > 0 && (
        <section className="mt-14">
          <SectionHead eyebrow="Not measured" title="Excluded from the score" />
          <ul className="space-y-2 text-sm">{graph.missing_evidence.map((m: any) => <li key={m.organ} className="flex gap-4"><span className="w-28 capitalize">{m.organ}</span><span className="muted">{m.reason}</span></li>)}</ul>
        </section>
      )}
      <Note>{Object.entries(graph.relationship_types || {}).map(([k, v]) => `${REL[k]?.label}: ${v}`).join(" · ")}</Note>
    </div>
  );
}

function Row({ k, v }: { k: string; v: any }) {
  return <div><dt className="label">{k}</dt><dd className="mt-0.5 break-words">{v ?? "—"}</dd></div>;
}
