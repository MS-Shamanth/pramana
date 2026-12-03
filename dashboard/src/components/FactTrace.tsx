import { useLayoutEffect, useRef, useState } from "react";
import { SENSOR_LABEL, STATUS_LABEL, valueLabel } from "../labels";
import type { Fact, FactStatus, HistoryPoint, Sensor } from "../types";
import { SENSORS } from "../types";

/**
 * How Pramana came to know one fact, over the last two minutes: how sure it was of the fact's
 * current value (the line, drawn in the style of how it was known at each moment), what each
 * sensor's evidence said about that value (bars up for, down against), when sensors failed, and
 * the moments the fact changed. Everything comes from the same per-step output as the ledger.
 */

const SPAN_S = 120;
const STEP_S = 0.5;
const LABEL_W = 112;
const CHART_H = 84;
const LANE_H = 26;
const LANE_GAP = 6;
const FULL_BAR = 0.8; // weighted log-likelihood ratio per step drawn at full height
const DASH: Record<FactStatus, string | undefined> = { observed: undefined, inferred: "6 4", remembered: "1.5 4", unknown: undefined };

function useWidth(): [React.RefObject<HTMLDivElement | null>, number] {
  const ref = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(640);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    setWidth(Math.max(300, Math.round(el.getBoundingClientRect().width)));
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(300, Math.round(entry.contentRect.width))));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

/** Probability of ``value`` at one step (exact when the step carries every value's probability). */
function probabilityOf(point: HistoryPoint["facts"][string], value: string): number {
  if (point.pv && value in point.pv) return point.pv[value];
  return point.value === value ? point.p : 1 - point.p; // older history: exact for yes/no facts
}

/** How strongly one sensor's evidence at one step bore on ``index``: for (+) or against (−). */
function supportFor(ll: number[], index: number): number {
  if (index < 0 || index >= ll.length) return 0;
  const others = ll.filter((_, i) => i !== index);
  return others.length ? ll[index] - Math.max(...others) : 0;
}

function ago(now: number, t: number): string {
  const s = Math.max(0, Math.round(now - t));
  return s < 60 ? `${s} s ago` : `${Math.floor(s / 60)} min ${s % 60} s ago`;
}

interface Change {
  t: number;
  text: string;
  cause: string | null;
}

export function FactTrace({ fact, history, now }: { fact: Fact; history: HistoryPoint[]; now: number }) {
  const [box, width] = useWidth();
  const left = now - SPAN_S;
  const inner = width - LABEL_W;
  const x = (t: number) => LABEL_W + Math.max(0, Math.min(1, (t - left) / SPAN_S)) * inner;
  const points = history.filter((p) => p.t >= left - STEP_S && p.t <= now + 0.01 && p.facts[fact.key]);
  const values = Object.keys(fact.probabilities);
  const index = values.indexOf(fact.value);
  const current = valueLabel(fact.key, fact.value);

  // Sensors that can inform this fact: any that gave evidence, are silent, or have failed.
  const seen = new Set<Sensor>([...fact.evidence.map((e) => e.sensor), ...fact.unavailable, ...fact.silent]);
  for (const p of points) for (const [s] of p.facts[fact.key].ev ?? []) seen.add(s);
  const sensors = SENSORS.filter((s) => seen.has(s));

  // The line: one path per run of the same status, so the line style changes where the way of
  // knowing changed. Runs share their end points, so the line never breaks.
  const yP = (p: number) => 6 + (1 - p) * (CHART_H - 12);
  const runs: { status: FactStatus; d: string }[] = [];
  let prev: { x: number; y: number } | null = null;
  for (const p of points) {
    const point = p.facts[fact.key];
    const pt = { x: x(p.t), y: yP(probabilityOf(point, fact.value)) };
    const last = runs[runs.length - 1];
    if (!last || last.status !== point.status) {
      runs.push({ status: point.status, d: prev ? `M ${prev.x} ${prev.y} L ${pt.x} ${pt.y}` : `M ${pt.x} ${pt.y}` });
    } else {
      last.d += ` L ${pt.x} ${pt.y}`;
    }
    prev = pt;
  }

  // Moments the fact changed, with the sensor change that came just before, if any.
  const changes: Change[] = [];
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1].facts[fact.key];
    const b = points[i].facts[fact.key];
    if (a.status === b.status && a.value === b.value) continue;
    const t = points[i].t;
    let cause: string | null = null;
    for (let j = i; j > 0 && t - points[j].t <= 3; j--) {
      for (const s of sensors) {
        const before = points[j - 1].health[s];
        const after = points[j].health[s];
        if (before !== after && !cause) {
          cause = after === "FAILED" ? `${SENSOR_LABEL[s]} failed` : before === "FAILED" ? `${SENSOR_LABEL[s]} back` : null;
        }
      }
    }
    const what =
      a.value !== b.value
        ? `${valueLabel(fact.key, a.value)} → ${valueLabel(fact.key, b.value)}`
        : `${STATUS_LABEL[a.status]} → ${STATUS_LABEL[b.status]}`;
    const how = a.value !== b.value ? `, ${STATUS_LABEL[b.status].toLowerCase()}` : "";
    changes.push({ t, text: `${what}${how}`, cause });
  }
  const recent = changes.slice(-4).reverse();

  const lanesTop = CHART_H + 24;
  const height = lanesTop + sensors.length * (LANE_H + LANE_GAP) + 18;
  const barW = Math.max(1, (inner / (SPAN_S / STEP_S)) * 0.7);
  const ticks = [120, 90, 60, 30, 0];

  return (
    <div className="trace" onClick={(e) => e.stopPropagation()}>
      <p className="trace-lede">
        How sure Pramana was that <b>{current.toLowerCase()}</b>, and what each sensor said about it.
      </p>
      <div ref={box} className="trace-box">
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`History of ${fact.title} over the last two minutes`}>
          {ticks.map((t) => (
            <line key={`g${t}`} x1={x(now - t)} x2={x(now - t)} y1={0} y2={height - 16} className="tl-grid" />
          ))}
          <text x={0} y={yP(1) + 4} className="tl-axis">100%</text>
          <text x={0} y={yP(0.5) + 4} className="tl-axis">50%</text>
          <text x={0} y={yP(0) + 4} className="tl-axis">0%</text>
          <line x1={LABEL_W} x2={width} y1={yP(0.5)} y2={yP(0.5)} className="trace-half" />

          {changes.map((c) => (
            <line key={`c${c.t}`} x1={x(c.t)} x2={x(c.t)} y1={2} y2={CHART_H - 2} className="trace-change" />
          ))}
          {runs.map((r, i) => (
            <path key={i} d={r.d} className={`trace-line ${r.status}`} strokeDasharray={DASH[r.status]} />
          ))}
          {sensors.map((s, i) => {
            const top = lanesTop + i * (LANE_H + LANE_GAP);
            const mid = top + LANE_H / 2;
            const failed: { a: number; b: number }[] = [];
            for (const p of points) {
              if (p.health[s] !== "FAILED") continue;
              const run = failed[failed.length - 1];
              if (run && p.t - run.b <= STEP_S * 1.5) run.b = p.t;
              else failed.push({ a: p.t, b: p.t });
            }
            return (
              <g key={s}>
                <text x={0} y={mid + 4} className="tl-label sensor">{SENSOR_LABEL[s]}</text>
                <rect x={LABEL_W} y={top} width={inner} height={LANE_H} rx={3} className="tl-lane" />
                {failed.map((f) => (
                  <rect key={f.a} x={x(f.a - STEP_S / 2)} y={top} width={Math.max(1, x(f.b + STEP_S / 2) - x(f.a - STEP_S / 2))} height={LANE_H} rx={3} className="trace-failed">
                    <title>{SENSOR_LABEL[s]} failed</title>
                  </rect>
                ))}
                <line x1={LABEL_W} x2={width} y1={mid} y2={mid} className="trace-mid" />
                {points.map((p) => {
                  const ev = p.facts[fact.key].ev?.find(([sensor]) => sensor === s);
                  if (!ev) return null;
                  const v = supportFor(ev[1], index);
                  const h = Math.min(1, Math.abs(v) / FULL_BAR) * (LANE_H / 2 - 2);
                  if (h < 0.5) return null;
                  return <rect key={p.t} x={x(p.t) - barW / 2} y={v > 0 ? mid - h : mid} width={barW} height={h} className={v > 0 ? "trace-for" : "trace-against"} />;
                })}
                {failed.length > 0 && (
                  <text x={x(failed[failed.length - 1].a - STEP_S / 2) + 6} y={top + 11} className="trace-failed-label">failed</text>
                )}
              </g>
            );
          })}
          <line x1={width - 0.75} x2={width - 0.75} y1={0} y2={height - 16} className="tl-now" />
          {ticks.map((t) => (
            <text key={t} x={x(now - t)} y={height - 2} className="tl-axis" textAnchor={t === 0 ? "end" : t === 120 ? "start" : "middle"}>
              {t === 0 ? "now" : `−${t}s`}
            </text>
          ))}
        </svg>
      </div>
      <div className="trace-foot">
        <span className="trace-key">
          <i className="key-line observed" />observed <i className="key-line inferred" />inferred <i className="key-line remembered" />remembered
          <i className="key-bar for" />evidence for <i className="key-bar against" />against
        </span>
        {recent.length ? (
          <ol className="trace-changes">
            {recent.map((c) => (
              <li key={c.t}>
                <span className="mono">{ago(now, c.t)}</span>
                <span>
                  {c.text}
                  {c.cause && <span className="muted"> · {c.cause}</span>}
                </span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="muted">No change in the last two minutes.</p>
        )}
      </div>
    </div>
  );
}
