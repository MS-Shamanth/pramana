import { useState } from "react";
import { SensorIcon } from "../icons";
import { HEALTH_LABEL, SENSOR_LABEL, fixed, reasonText } from "../labels";
import { post } from "../live";
import { useTween } from "../motion";
import type { Sensor, Snapshot } from "../types";
import { SENSORS } from "../types";

const KEY_STATS: Record<Sensor, [string, string, number, string][]> = {
  camera: [["fps", "", 0, " fps"], ["brightness", "light ", 0, ""]],
  microphone: [["level_dbfs", "", 0, " dBFS"], ["noise_floor_dbfs", "floor ", 0, ""]],
  phone: [["rate_hz", "", 0, " Hz"], ["lag_s", "lag ", 2, " s"]],
};

function SensorRow({ sensor, snapshot, readOnly }: { sensor: Sensor; snapshot: Snapshot; readOnly: boolean }) {
  const health = snapshot.health[sensor];
  const active = snapshot.failures[sensor];
  const reliability = snapshot.scene?.reliability?.[sensor];
  const weight = useTween(reliability?.weight ?? (health.status === "FAILED" ? 0 : 1));
  const [error, setError] = useState<string | null>(null);
  const toggle = async (kind: string) => {
    setError(null);
    try {
      await post("/api/failure", { sensor, kind: active === kind ? null : kind });
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const reason = health.reasons.length ? reasonText(health.reasons) : snapshot.enabled[sensor] ? "working" : "turned off";
  const stats = KEY_STATS[sensor]
    .map(([key, label, digits, unit]) => {
      const v = health.stats?.[key];
      return v === null || v === undefined ? null : `${label}${fixed(v, digits)}${unit}`;
    })
    .filter(Boolean)
    .join("  ·  ");
  return (
    <div className={`sensor ${health.status}`}>
      <div className="sensor-head">
        <SensorIcon sensor={sensor} />
        <span className="sensor-name">{SENSOR_LABEL[sensor]}</span>
        <span className={`health ${health.status}`}>
          <span className={`dot ${health.status}`} />
          {HEALTH_LABEL[health.status]}
        </span>
      </div>
      <div className="sensor-body">
        <span className="sensor-reason">{reason}</span>
        <div
          className="weight"
          title={
            reliability
              ? `Counts as evidence: health ${Math.round(reliability.health * 100)}% × trust ${Math.round(reliability.trust * 100)}%. Trust rebuilds over 2 s after a recovery.`
              : "How much this sensor's evidence counts"
          }
        >
          <span className="weight-track">
            <i className={health.status} style={{ transform: `scaleX(${weight})` }} />
          </span>
          <span className="mono">{Math.round(weight * 100)}%</span>
        </div>
        {reliability && reliability.trust < 0.999 && <span className="rebuilding">rebuilding trust after recovery</span>}
        {stats && <span className="sensor-stats mono">{stats}</span>}
        <div className="breaks" role="group" aria-label={`Simulate a ${SENSOR_LABEL[sensor].toLowerCase()} failure`}>
          {snapshot.failure_kinds[sensor].map((kind) => (
            <button
              key={kind}
              type="button"
              className={active === kind ? "break on" : "break"}
              onClick={() => toggle(kind)}
              disabled={readOnly}
              aria-pressed={active === kind}
              title={readOnly ? "In the replay, sensors fail when the script says so" : `Simulate a ${kind}`}
            >
              {kind}
            </button>
          ))}
        </div>
        {error && <div className="error">{error}</div>}
      </div>
    </div>
  );
}

export function SensorPanel({ snapshot, readOnly = false }: { snapshot: Snapshot; readOnly?: boolean }) {
  return (
    <div className="sensors">
      {SENSORS.map((s) => (
        <SensorRow key={s} sensor={s} snapshot={snapshot} readOnly={readOnly} />
      ))}
    </div>
  );
}
