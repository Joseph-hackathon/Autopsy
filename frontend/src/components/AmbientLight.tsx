"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Soft light drawn live on the page, not a picture: a few blurred bands of light, each on its own slow path,
 * each answering the pointer at a different depth, with film grain over them. It fills whatever box it sits in.
 */
export default function AmbientLight({ className = "" }: { className?: string }) {
  const root = useRef<HTMLDivElement>(null);
  const [on, setOn] = useState(false);
  useEffect(() => { const id = requestAnimationFrame(() => setOn(true)); return () => cancelAnimationFrame(id); }, []);

  useEffect(() => {
    const el = root.current;
    if (!el || !window.matchMedia("(pointer: fine)").matches || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0, tx = 0, ty = 0, x = 0, y = 0;
    const tick = () => {
      x += (tx - x) * 0.05; y += (ty - y) * 0.05;
      el.style.setProperty("--px", x.toFixed(3));
      el.style.setProperty("--py", y.toFixed(3));
      raf = Math.abs(tx - x) + Math.abs(ty - y) > 0.001 ? requestAnimationFrame(tick) : 0;
    };
    const onMove = (e: PointerEvent) => {
      tx = e.clientX / window.innerWidth - 0.5; ty = e.clientY / window.innerHeight - 0.5;
      if (!raf) raf = requestAnimationFrame(tick);
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => { window.removeEventListener("pointermove", onMove); cancelAnimationFrame(raf); };
  }, []);

  return (
    <div ref={root} className={`amb ${className}`} data-on={on} aria-hidden="true">
      <i className="amb-band amb-a" />
      <i className="amb-band amb-a2" />
      <i className="amb-band amb-b" />
      <i className="amb-band amb-c" />
      <i className="amb-grain" />
    </div>
  );
}
