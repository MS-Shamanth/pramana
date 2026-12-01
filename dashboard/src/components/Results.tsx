import { useEffect, useState } from "react";
import { fixed } from "../labels";

type Metrics = Record<string, number>;
type Summary = Record<string, Record<string, Record<string, Metrics> | number>>;

const CONDITIONS: [string, string][] = [
  ["normal", "All sensors"],
  ["camera_failure", "Camera failed"],
  ["audio_failure", "Microphone failed"],
  ["motion_failure", "Phone failed"],
];
const METHODS: [string, string][] = [
  ["pramana", "Pramana"],
  ["last_observation", "B1 last observation"],
  ["equal_weight", "B2 equal weights"],
  ["full_input", "B3 full-input model"],
];

interface Bin {
  lo: number;
  hi: number;
  n: number;
  confidence: number;
  accuracy: number;
}
interface Reliability {
  n: number;
  ece: number | null;
  brier: number | null;
  bins: Bin[];
}
type Calibration = Record<string, { temperature: number; before: Reliability; after: Reliability }>;

/** Confidence against accuracy: points on the diagonal are calibrated. */
function ReliabilityChart({ label, c }: { label: string; c: { temperature: number; before: Reliability; after: Reliability } }) {
  const S = 120;
  const x = (v: number) => 12 + v * S;
  const y = (v: number) => 12 + (1 - v) * S;
  const total = Math.max(c.before.n, 1);
  const r = (n: number) => 2.5 + 6 * Math.sqrt(n / total);
  return (
    <figure className="reliability">
      <svg viewBox={`0 0 ${S + 24} ${S + 36}`} role="img" aria-label={`Reliability for ${label}`}>
        <rect x={x(0)} y={y(1)} width={S} height={S} className="frame" />
        <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} className="diagonal" />
        {c.before.bins.map((b) => (
          <circle key={`b${b.lo}`} cx={x(b.confidence)} cy={y(b.accuracy)} r={r(b.n)} className="before" />
        ))}
        {c.after.bins.map((b) => (
          <circle key={`a${b.lo}`} cx={x(b.confidence)} cy={y(b.accuracy)} r={r(b.n)} className="after" />
        ))}
        <text x={x(0.5)} y={S + 30} textAnchor="middle">confidence</text>
      </svg>
      <figcaption>
        <b>{label}</b>
        <span>
          ECE {fixed(c.before.ece, 3)} → {fixed(c.after.ece, 3)} · T = {fixed(c.temperature)}
        </span>
      </figcaption>
    </figure>
  );
}

/** Experiment summary from `pramana evaluate`: balanced accuracy averaged over the states. */
export function Results() {
  const [data, setData] = useState<{ available: boolean; sessions?: string[]; summary?: Summary; calibration?: Calibration } | null>(null);
  useEffect(() => {
    fetch("/api/results")
      .then((r) => r.json())
      .then(setData)
      .catch(() => setData({ available: false }));
  }, []);
  if (!data?.available || !data.summary) return null;
  const summary = data.summary;
  const mean = (condition: string, method: string, metric: string) => {
    const byState = summary[condition]?.[method] as Record<string, Metrics> | undefined;
    if (!byState) return null;
    const values = Object.values(byState)
      .map((m) => m[metric])
      .filter((v) => typeof v === "number" && !Number.isNaN(v));
    return values.length ? values.reduce((a, b) => a + b, 0) / values.length : null;
  };
  return (
    <section className="card results-card">
      <header className="block-head">
        <h2>Experiments</h2>
        <span className="muted">held-out sessions: {data.sessions?.join(", ")}</span>
      </header>
      <table className="results">
        <thead>
          <tr>
            <th>Method</th>
            {CONDITIONS.map(([key, label]) => (
              <th key={key}>{label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {METHODS.map(([method, label]) => (
            <tr key={method} className={method === "pramana" ? "ours" : ""}>
              <td>{label}</td>
              {CONDITIONS.map(([condition]) => {
                const acc = mean(condition, method, "balanced_accuracy");
                const brier = mean(condition, method, "brier");
                return (
                  <td key={condition}>
                    {acc === null ? "–" : fixed(acc)}
                    <span className="brier">{brier === null ? "" : ` · ${fixed(brier)}`}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint">Balanced accuracy (higher is better) · Brier score (lower is better), averaged over the scene states.</p>
      {data.calibration && (
        <>
          <h3 className="sub-head">How honest the probabilities are</h3>
          <div className="reliability-row">
            {CONDITIONS.filter(([key]) => data.calibration?.[key]?.before.n).map(([key, label]) => (
              <ReliabilityChart key={key} label={label} c={data.calibration![key]} />
            ))}
          </div>
          <p className="hint">
            Each circle is a group of held-out predictions: how confident Pramana was (across) against how often it was right (up). On the
            diagonal, a 90% claim is right 90% of the time. Hollow: as computed; filled: after temperature scaling fitted on the other sessions.
          </p>
        </>
      )}
    </section>
  );
}
