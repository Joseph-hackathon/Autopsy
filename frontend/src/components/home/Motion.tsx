"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Glide: drop inside any .hm-tabs container. A thumb follows the selected tab (aria-selected / aria-checked),
 * so the selection slides instead of jumping.
 */
export function Glide() {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const thumb = ref.current, box = thumb?.parentElement;
    if (!thumb || !box) return;
    box.classList.add("has-glide");
    const place = (animate: boolean) => {
      const sel = box.querySelector<HTMLElement>('[aria-selected="true"], [aria-checked="true"]');
      if (!sel) { thumb.style.opacity = "0"; return; }
      if (!animate) thumb.style.transition = "none";
      thumb.style.opacity = "1";
      thumb.style.width = `${sel.offsetWidth}px`;
      thumb.style.height = `${sel.offsetHeight}px`;
      thumb.style.transform = `translate(${sel.offsetLeft}px, ${sel.offsetTop}px)`;
      if (!animate) requestAnimationFrame(() => { thumb.style.transition = ""; });
    };
    place(false);
    const mo = new MutationObserver(() => place(true));
    mo.observe(box, { attributes: true, subtree: true, attributeFilter: ["aria-selected", "aria-checked"] });
    const ro = new ResizeObserver(() => place(false));
    ro.observe(box);
    return () => { mo.disconnect(); ro.disconnect(); };
  }, []);
  return <span ref={ref} className="glide" aria-hidden="true" />;
}

/**
 * CountUp: animates the number inside a string ("$341.23M", "7", "34.43%") the first time it scrolls into view.
 * Non-numeric values render as they are.
 */
export function CountUp({ value, ms = 900 }: { value: string; ms?: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const m = String(value).match(/^([^\d-]*)(-?[\d,]*\.?\d+)(.*)$/);
  const [shown, setShown] = useState(m ? `${m[1]}${(0).toFixed((m[2].split(".")[1] || "").length)}${m[3]}` : value);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- non-numeric values show as they are
    if (!m) { setShown(value); return; }
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const target = parseFloat(m[2].replace(/,/g, ""));
    const decimals = (m[2].split(".")[1] || "").length;
    let alive = true;
    const run = () => {
      if (reduce) { setShown(value); return; }
      const t0 = performance.now();
      const tick = (t: number) => {
        if (!alive) return;
        const p = Math.max(0, Math.min(1, (t - t0) / ms)), e = 1 - Math.pow(1 - p, 3);   // the first frame can be stamped before t0
        const v = target * e;
        setShown(`${m[1]}${v.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}${m[3]}`);
        if (p < 1) requestAnimationFrame(tick); else setShown(value);
      };
      requestAnimationFrame(tick);
    };
    const el = ref.current;
    if (!el) { run(); return () => { alive = false; }; }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { io.disconnect(); run(); } }, { threshold: .05 });
    io.observe(el);
    return () => { alive = false; io.disconnect(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);
  return <span ref={ref} style={{ fontVariantNumeric: "tabular-nums" }}>{shown}</span>;
}
