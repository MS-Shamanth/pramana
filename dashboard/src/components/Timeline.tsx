import { SENSOR_LABEL, valueLabel } from "../labels";
import type { Fact, HistoryPoint } from "../types";
import { SENSORS } from "../types";

const SPAN_S = 120;
const ROW = 22;
const LABEL_W = 150;

const HEALTH_COLOR = { OK: "var(--ok)", DEGRADED: "var(--deg)", FAILED: "var(--fail)" } as const;
const STATUS_COLOR = {
  observed: "var(--observed)",
  inferred: "var(--inferred)",
  remembered: "var(--remembered)",
  unknown: "var(--unknown)",
} as const;

/** The last two minutes: sensor health on top, then each fact's status and value. */
export function Timeline({ history, facts, now }: { history: HistoryPoint[]; facts: Fact[]; now: number }) {
  const width = 1000;
  const rows = [...SENSORS.map((s) => ({ kind: "sensor" as const, key: s })), ...facts.map((f) => ({ kind: "fact" as const, key: f.key }))];
  const height = rows.length * ROW + 26;
  const x = (t: number) => LABEL_W + ((t - (now - SPAN_S)) / SPAN_S) * (width - LABEL_W - 8);
  const step = ((width - LABEL_W - 8) / SPAN_S) * 0.5 + 0.6;
  const title = (key: string) => facts.find((f) => f.key === key)?.title ?? key;

  return (
    <svg className="timeline" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" role="img" aria-label="Timeline of the last two minutes">
      {rows.map((row, i) => (
        <g key={row.key} transform={`translate(0 ${i * ROW})`}>
          <text x={8} y={ROW / 2 + 4} className={row.kind === "sensor" ? "tl-label sensor" : "tl-label"}>
            {row.kind === "sensor" ? SENSOR_LABEL[row.key as keyof typeof SENSOR_LABEL] : title(row.key)}
          </text>
          <rect x={LABEL_W} y={3} width={width - LABEL_W - 8} height={ROW - 6} rx={4} className="tl-bg" />
          {history.map((p) => {
            if (p.t < now - SPAN_S) return null;
            if (row.kind === "sensor") {
              const status = p.health[row.key as keyof typeof p.health];
              return <rect key={p.t} x={x(p.t)} y={3} width={step} height={ROW - 6} fill={HEALTH_COLOR[status]} opacity={0.85} />;
            }
            const f = p.facts[row.key];
            if (!f) return null;
            return (
              <rect key={p.t} x={x(p.t)} y={3} width={step} height={ROW - 6} fill={STATUS_COLOR[f.status]} opacity={f.status === "unknown" ? 0.35 : 0.35 + 0.6 * f.p}>
                <title>{`${valueLabel(row.key, f.value)} · ${f.status} · ${Math.round(f.p * 100)}%`}</title>
              </rect>
            );
          })}
        </g>
      ))}
      <g transform={`translate(0 ${rows.length * ROW + 4})`}>
        {[120, 90, 60, 30, 0].map((ago) => (
          <text key={ago} x={x(now - ago)} y={14} className="tl-axis" textAnchor={ago === 0 ? "end" : "middle"}>
            {ago === 0 ? "now" : `−${ago} s`}
          </text>
        ))}
      </g>
    </svg>
  );
}
