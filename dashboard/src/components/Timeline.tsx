import { useLayoutEffect, useRef, useState } from "react";
import { HEALTH_LABEL, SENSOR_LABEL, STATUS_LABEL, valueLabel } from "../labels";
import type { Fact, HealthStatus, HistoryPoint } from "../types";
import { SENSORS } from "../types";

const SPAN_S = 120;
const LANE = 12; // lane height
const GAP = 10; // between lanes
const GROUP_GAP = 18; // between the sensor lanes and the fact lanes
const LABEL_W = 120;
const STEP_S = 0.5;

const HEALTH_CLASS: Record<HealthStatus, string> = { OK: "h-ok", DEGRADED: "h-deg", FAILED: "h-fail" };

interface Run {
  start: number;
  end: number;
  cls: string;
  title: string;
}

/** Merge consecutive points with the same state into one run, so lanes read as ribbons. */
function runs(points: HistoryPoint[], pick: (p: HistoryPoint) => { cls: string; title: string } | null): Run[] {
  const out: Run[] = [];
  for (const p of points) {
    const s = pick(p);
    if (!s) continue;
    const last = out[out.length - 1];
    if (last && last.cls === s.cls && last.title === s.title && p.t - last.end <= STEP_S * 1.5) {
      last.end = p.t;
    } else {
      out.push({ start: p.t, end: p.t, cls: s.cls, title: s.title });
    }
  }
  return out;
}

/** Width of an element in CSS pixels, kept up to date (so the chart draws at its real size). */
function useWidth(fallback: number): [React.RefObject<HTMLDivElement | null>, number] {
  const ref = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    setWidth(Math.max(320, Math.round(el.getBoundingClientRect().width))); // before the first paint
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(320, Math.round(entry.contentRect.width))));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

/** The last two minutes: sensor health on top, then how each fact was known. */
export function Timeline({ history, facts, now }: { history: HistoryPoint[]; facts: Fact[]; now: number }) {
  const [box, WIDTH] = useWidth(800);
  const left = now - SPAN_S;
  const inner = WIDTH - LABEL_W;
  const x = (t: number) => LABEL_W + Math.max(0, Math.min(1, (t - left) / SPAN_S)) * inner;
  const points = history.filter((p) => p.t >= left - STEP_S);

  const lanes = [
    ...SENSORS.map((s) => ({
      key: s,
      label: SENSOR_LABEL[s],
      sensor: true,
      runs: runs(points, (p) => ({ cls: HEALTH_CLASS[p.health[s]], title: `${SENSOR_LABEL[s]} ${HEALTH_LABEL[p.health[s]].toLowerCase()}` })),
    })),
    ...facts.map((f) => ({
      key: f.key,
      label: f.title,
      sensor: false,
      runs: runs(points, (p) => {
        const v = p.facts[f.key];
        return v ? { cls: `s-${v.status}`, title: `${valueLabel(f.key, v.value)}, ${STATUS_LABEL[v.status].toLowerCase()}` } : null;
      }),
    })),
  ];
  const y = (i: number) => i * (LANE + GAP) + (i >= SENSORS.length ? GROUP_GAP : 0);
  const height = y(lanes.length - 1) + LANE + 28;
  const ticks = [120, 90, 60, 30, 0];

  return (
    <div ref={box} className="timeline-box">
    <svg className="timeline" width={WIDTH} height={height} viewBox={`0 0 ${WIDTH} ${height}`} role="img" aria-label="Sensor health and how each fact was known over the last two minutes">
      {ticks.map((ago) => (
        <line key={`g${ago}`} x1={x(now - ago)} x2={x(now - ago)} y1={0} y2={height - 22} className="tl-grid" />
      ))}
      {lanes.map((lane, i) => (
        <g key={lane.key} transform={`translate(0 ${y(i)})`}>
          <text x={0} y={LANE - 2} className={lane.sensor ? "tl-label sensor" : "tl-label"}>
            {lane.label}
          </text>
          <rect x={LABEL_W} y={0} width={inner} height={LANE} rx={3} className="tl-lane" />
          {lane.runs.map((r) => {
            const x0 = x(r.start - STEP_S / 2);
            const x1 = x(r.end + STEP_S / 2);
            if (x1 - x0 < 0.5) return null;
            return (
              <rect key={`${r.start}-${r.cls}`} x={x0} y={0} width={x1 - x0} height={LANE} rx={3} className={`tl-run ${r.cls}`}>
                <title>{r.title}</title>
              </rect>
            );
          })}
        </g>
      ))}
      <line x1={WIDTH - 0.75} x2={WIDTH - 0.75} y1={0} y2={height - 22} className="tl-now" />
      {ticks.map((ago) => (
        <text key={ago} x={x(now - ago)} y={height - 6} className="tl-axis" textAnchor={ago === 0 ? "end" : ago === 120 ? "start" : "middle"}>
          {ago === 0 ? "now" : `−${ago}s`}
        </text>
      ))}
    </svg>
    </div>
  );
}
