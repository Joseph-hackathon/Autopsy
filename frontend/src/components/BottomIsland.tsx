"use client";

import Link from "next/link";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

/**
 * Bottom island for phones and tablets: one floating bar with a few destinations, icon over a short label.
 * The active item sits on a soft pill that glides between items. It respects the device safe area, and it steps
 * aside while the keyboard is up so it never covers what you are typing. Hidden on desktop widths.
 */
export type IslandItem = {
  k: string;
  label: string;
  icon: React.ReactNode;
  href?: string;
  onClick?: () => void;
};

export default function BottomIsland({ items, active, label = "Main" }: { items: IslandItem[]; active?: string; label?: string }) {
  const bar = useRef<HTMLElement>(null);
  const [pill, setPill] = useState<{ x: number; w: number } | null>(null);
  const [typing, setTyping] = useState(false);

  // place the pill under the active item, and keep it there when the bar resizes
  useLayoutEffect(() => {
    const el = bar.current;
    if (!el) return;
    const place = () => {
      const a = el.querySelector<HTMLElement>(`[data-k="${active}"]`);
      setPill(a ? { x: a.offsetLeft, w: a.offsetWidth } : null);
    };
    place();
    const ro = new ResizeObserver(place);
    ro.observe(el);
    return () => ro.disconnect();
  }, [active, items.length]);

  // step aside while a text field has focus (the on-screen keyboard is up)
  useEffect(() => {
    const isField = (t: EventTarget | null) => t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement || (t instanceof HTMLElement && t.isContentEditable);
    const on = (e: FocusEvent) => { if (isField(e.target)) setTyping(true); };
    const off = () => window.setTimeout(() => setTyping(isField(document.activeElement)), 60);
    document.addEventListener("focusin", on);
    document.addEventListener("focusout", off);
    return () => { document.removeEventListener("focusin", on); document.removeEventListener("focusout", off); };
  }, []);

  return (
    <nav ref={bar} className="island" aria-label={label} data-away={typing}>
      {pill && <span className="island-pill" aria-hidden="true" style={{ transform: `translateX(${pill.x}px)`, width: pill.w }} />}
      {items.map(it => {
        const inner = (
          <>
            <span className="island-icon" aria-hidden="true">{it.icon}</span>
            <span className="island-label">{it.label}</span>
          </>
        );
        const common = { "data-k": it.k, "data-on": active === it.k, className: "island-item" } as const;
        return it.href
          ? <Link key={it.k} href={it.href} {...common} aria-current={active === it.k ? "page" : undefined} onClick={it.onClick}>{inner}</Link>
          : <button key={it.k} type="button" {...common} aria-pressed={active === it.k} onClick={it.onClick}>{inner}</button>;
      })}
    </nav>
  );
}

/* 20 px stroke icons, one family */
const s = { width: 20, height: 20, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
export const Icons = {
  home: <svg {...s}><path d="M4 10.5 12 4l8 6.5V20h-5.5v-5h-5v5H4z" /></svg>,
  cases: <svg {...s}><path d="M4 6h16M4 12h16M4 18h10" /></svg>,
  search: <svg {...s}><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4.2-4.2" /></svg>,
  ask: <svg {...s}><path d="M12 3.5l1.9 5 5.1 1.8-4.6 2.6L13 18.5l-1-5.4-5-2.2 5-1.6z" /></svg>,
  stocks: <svg {...s}><path d="M4 18 9.5 12l3.5 3.5L20 8" /><path d="M15 8h5v5" /></svg>,
  crypto: <svg {...s}><circle cx="12" cy="12" r="8" /><path d="M9.5 8.5h4a2 2 0 0 1 0 4h-4m0 0h4.5a2 2 0 0 1 0 4H9.5zM11 7v1.5m0 8V18" /></svg>,
  strategy: <svg {...s}><path d="M5 6h14M5 12h9M5 18h5" /><circle cx="18" cy="15.5" r="2.5" /></svg>,
  index: <svg {...s}><rect x="4" y="12" width="3.5" height="8" rx="1" /><rect x="10.25" y="7" width="3.5" height="13" rx="1" /><rect x="16.5" y="4" width="3.5" height="16" rx="1" /></svg>,
  back: <svg {...s}><path d="M15 5l-7 7 7 7" /></svg>,
  sections: <svg {...s}><rect x="4" y="4" width="7" height="7" rx="1.5" /><rect x="13" y="4" width="7" height="7" rx="1.5" /><rect x="4" y="13" width="7" height="7" rx="1.5" /><rect x="13" y="13" width="7" height="7" rx="1.5" /></svg>,
  report: <svg {...s}><path d="M7 3.5h7l4 4V20a.5.5 0 0 1-.5.5h-10.5A.5.5 0 0 1 6.5 20V4a.5.5 0 0 1 .5-.5z" /><path d="M14 3.5V8h4M9.5 12.5h5M9.5 16h5" /></svg>,
  market: <svg {...s}><path d="M4 19h16" /><path d="M6 16v-4M10 16V8M14 16v-6M18 16V5" /></svg>,
  watch: <svg {...s}><path d="M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12z" /><circle cx="12" cy="12" r="2.8" /></svg>,
  portfolio: <svg {...s}><rect x="3.5" y="7" width="17" height="12.5" rx="2.5" /><path d="M9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M3.5 12.5h17" /></svg>,
};


/** Report sections as a bottom sheet: every section one tap away, the current one marked. */
export function SectionsSheet({ tabs, active, onPick, onClose }: {
  tabs: { k: string; label: string; count?: number }[]; active: string; onPick: (k: string) => void; onClose: () => void;
}) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  return (
    <div className="sx-wrap" role="dialog" aria-label="Report sections">
      <button type="button" className="sx-scrim" aria-label="Close" onClick={onClose} tabIndex={-1} />
      <div className="sx-sheet">
        <span className="sx-grab" aria-hidden="true" />
        <span className="hm-stat-label sx-title">Sections</span>
        <ul className="sx-list">
          {tabs.map(t => (
            <li key={t.k}>
              <button type="button" className="sx-item" aria-current={active === t.k ? "true" : undefined} onClick={() => onPick(t.k)}>
                <span>{t.label}</span>
                {t.count !== undefined && <span className="sx-count">{t.count}</span>}
                {active === t.k && <span className="sx-here">Viewing</span>}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
