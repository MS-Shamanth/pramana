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

/** Experiment summary from `pramana evaluate`: balanced accuracy averaged over the states. */
export function Results() {
  const [data, setData] = useState<{ available: boolean; sessions?: string[]; summary?: Summary } | null>(null);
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
    <section className="panel">
      <h2>
        Experiments <span className="sub">held-out sessions: {data.sessions?.join(", ")}</span>
      </h2>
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
    </section>
  );
}
