"use client";

import { band } from "./Home";

/** Sentence case for engine labels that arrive in capitals. */
const sentence = (s?: string | null) => {
  if (!s) return "";
  const t = String(s).toLowerCase();
  return t.charAt(0).toUpperCase() + t.slice(1);
};

export function Delta({ value }: { value?: number | null }) {
  if (value === null || value === undefined) return <span className="rv-delta">—</span>;
  const up = value >= 0;
  return <span className="rv-delta" data-up={up}>{up ? "▲" : "▼"} {Math.abs(value).toFixed(2)}%</span>;
}

/** Compact money: $89.66K, $3.20K, $244.01M; small prices keep significant digits. */
export function money(v?: number | null, price = false) {
  if (v === null || v === undefined || isNaN(v)) return "—";
  const a = Math.abs(v);
  if (a >= 1e12) return `$${(v / 1e12).toFixed(2)}T`;
  if (a >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `$${(v / 1e6).toFixed(2)}M`;
  if (a >= 1e3 && !price) return `$${(v / 1e3).toFixed(2)}K`;
  if (a >= 1) return `$${v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  if (a === 0) return "$0";
  return `$${v.toPrecision(3)}`;
}

const ORGAN_ORDER = ["market", "liquidity", "trading", "holders", "access", "security", "development", "economics", "integrity"];

export default function ReportOverview({ result }: { result: any }) {
  const d = result.diagnosis || {};
  const vitals: [string, number | null][] = Object.entries(result.vital_scores || {}) as any;
  vitals.sort((a, b) => ORGAN_ORDER.indexOf(a[0]) - ORGAN_ORDER.indexOf(b[0]));
  const s = result.structural_signals || {};
  const signals: [string, any][] = [
    ["Death velocity", s.death_velocity],
    ["Liquidity half-life", s.liquidity_half_life],
    ["Activity survival", s.activity_survival],
    ["Sustainability ratio", s.sustainability],
    ["Funding efficiency", s.funding_efficiency],
  ].filter(([, v]) => v !== undefined && v !== null && v !== "UNKNOWN") as any;

  return (
    <div className="rv">
      {result.identity?.migration_detected && (
        <section className="hm-card rv-note">
          <b>Migrated asset</b>
          <span>This token was migrated to a new contract. Identity confidence is {result.identity.identity_confidence}%, and correlation weighting has been adjusted.</span>
        </section>
      )}

      {/* Verdict */}
      <section className="hm-card rv-verdict">
        <span className="rv-label">Verdict</span>
        <h3 className="rv-verdict-title">{sentence(d.verdict || result.risk_level)}</h3>
        <p className="rv-verdict-cause">
          {sentence(d.primary || "Unknown")}
          {d.secondary && <span> · {sentence(d.secondary)}</span>}
        </p>
        {d.failure_type && d.failure_type !== "NOT APPLICABLE" && <span className="rv-tag">{sentence(d.failure_type)}</span>}
      </section>

      <div className="rv-grid">
        {/* Vital signs */}
        <section className="hm-card rv-panel">
          <div className="rv-panel-head"><span className="rv-label">Vital signs</span><span className="rv-hint">0 healthy · 100 failed</span></div>
          <ul className="rv-vitals">
            {vitals.map(([k, v], i) => (
              <li key={k} style={{ ["--i" as any]: i }} data-band={v === null || v === undefined ? undefined : band(v).key}>
                <span className="rv-vital-name">{sentence(k)}</span>
                <span className="rv-vital-track">{v !== null && v !== undefined && <i style={{ width: `${Math.max(2, Math.min(100, v))}%` }} />}</span>
                <span className="rv-vital-val">{v ?? "No data"}</span>
              </li>
            ))}
          </ul>
        </section>

        {/* Structural signals */}
        <section className="hm-card rv-panel">
          <div className="rv-panel-head"><span className="rv-label">Structural signals</span></div>
          <dl className="rv-signals">
            {signals.map(([k, v]) => (
              <div key={k}><dt>{k}</dt><dd>{typeof v === "string" ? sentence(v) : String(v)}</dd></div>
            ))}
          </dl>
        </section>
      </div>

      {/* Evidence chain */}
      {result.timeline?.length > 0 && (
        <section className="hm-card rv-panel">
          <div className="rv-panel-head"><span className="rv-label">Evidence chain</span><span className="rv-hint">How the failure propagated</span></div>
          <ol className="rv-chain">
            {result.timeline.map((item: any, i: number) => {
              const [layer, certainty] = String(item.status || "").split("·").map((x: string) => x.trim());
              return (
                <li key={i} data-certainty={(certainty || "").toLowerCase()}>
                  <span className="rv-chain-when">{item.day}</span>
                  <span className="rv-chain-dot" aria-hidden="true" />
                  <div className="rv-chain-body">
                    <span className="rv-chain-layer">{sentence(layer)}{certainty && <em>{certainty.toLowerCase()}</em>}</span>
                    <p>{item.event === String(item.event).toUpperCase() ? sentence(item.event) : item.event}</p>
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      )}
    </div>
  );
}
