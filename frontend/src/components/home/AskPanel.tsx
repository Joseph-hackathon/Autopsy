"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

type Msg = { role: string; text: string };

const SUGGESTIONS = ["Why did it fail?", "What drives the death score?", "Is recovery possible?", "What should I watch next?"];

const band = (s?: number) => (s == null ? "" : s >= 90 ? "failed" : s >= 60 ? "risk" : s >= 40 ? "watch" : "healthy");

/**
 * Ask Autopsy: questions answered from this report's evidence. A docked sheet on desktop, a bottom sheet on phones.
 * Same language as the rest of the report: mono labels, list rows, plain readable answers, the "›" field.
 */
export default function AskPanel({ symbol, name, score, messages, onSend }: {
  symbol: string; name?: string; score?: number; messages: Msg[]; onSend: (text: string) => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const list = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
      if (e.key === "/" && !open && !(e.target instanceof HTMLInputElement) && !(e.target instanceof HTMLTextAreaElement)) { e.preventDefault(); setOpen(true); }
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open]);
  // with a keyboard and mouse the field is ready at once; on touch the keyboard waits until you tap the field
  useEffect(() => {
    if (open && window.matchMedia("(pointer: fine)").matches) setTimeout(() => input.current?.focus(), 120);
  }, [open]);
  // the bottom island on phones and tablets opens the panel too
  useEffect(() => {
    const o = () => setOpen(true);
    window.addEventListener("autopsy:ask", o);
    return () => window.removeEventListener("autopsy:ask", o);
  }, []);
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" }); }, [messages, busy, open]);

  const send = async (q: string) => {
    const t = q.trim();
    if (!t || busy) return;
    setText(""); setBusy(true);
    try { await onSend(t); } finally { setBusy(false); }
  };
  const asked = messages.some(m => m.role === "user");
  // the suggestions you have not asked yet stay at hand as follow-ups
  const next = SUGGESTIONS.filter(q => !messages.some(m => m.role === "user" && m.text === q)).slice(0, 2);

  return (
    <>
      <button type="button" className="ask-launch" data-open={open} onClick={() => setOpen(true)} aria-label={`Ask about ${symbol}`}>
        <span>Ask about {symbol}</span>
        <kbd aria-hidden="true">/</kbd>
      </button>

      {open && createPortal(
        <div className="ask-wrap" role="dialog" aria-modal="false" aria-label={`Ask about ${name || symbol}`}>
          <button type="button" className="ask-scrim" aria-label="Close" onClick={() => setOpen(false)} tabIndex={-1} />
          <div className="ask-panel">
            <span className="ask-grab" aria-hidden="true" />
            <header className="ask-head">
              <div className="ask-head-text">
                <span className="hm-stat-label">Ask Autopsy</span>
                <span className="ask-title">{name || symbol}</span>
                {score != null && <span className="ask-meta" data-band={band(score)}>{symbol} · death score <b>{score}</b></span>}
              </div>
              <button type="button" className="ask-close" onClick={() => setOpen(false)} aria-label="Close">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
              </button>
            </header>

            <div className="ask-list" ref={list}>
              {!asked && (
                <div className="ask-intro">
                  <p>Answers come from this report&apos;s evidence: market data, vital signs and the failure record.</p>
                  <ul className="ask-suggest" aria-label="Suggested questions">
                    {SUGGESTIONS.map(s => (
                      <li key={s}>
                        <button type="button" onClick={() => send(s)} disabled={busy}>
                          <span>{s}</span>
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {messages.filter(m => asked || m.role === "user").map((m, i) => (
                m.role === "user"
                  ? <p key={i} className="ask-q">{m.text}</p>
                  : <div key={i} className="ask-a"><span className="hm-stat-label">Autopsy</span><p>{m.text}</p></div>
              ))}
              {busy && <div className="ask-a ask-busy" role="status"><span className="hm-stat-label">Autopsy</span><p>Reading the evidence<i /><i /><i /></p></div>}
              {asked && !busy && next.length > 0 && (
                <ul className="ask-suggest ask-next" aria-label="Ask next">
                  {next.map(q => (
                    <li key={q}><button type="button" onClick={() => send(q)}><span>{q}</span>
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
                    </button></li>
                  ))}
                </ul>
              )}
            </div>

            <form className="ask-form" onSubmit={e => { e.preventDefault(); send(text); }}>
              <span className="ask-prompt" aria-hidden="true">›</span>
              <input ref={input} value={text} onChange={e => setText(e.target.value)} placeholder={`Ask about ${symbol}`} aria-label="Your question" autoComplete="off" enterKeyHint="send" />
              <button type="submit" disabled={!text.trim() || busy}>Ask</button>
            </form>
          </div>
        </div>,
        document.body,
      )}
    </>
  );
}
