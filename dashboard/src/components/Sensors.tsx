import { useState } from "react";
import { SensorIcon } from "../icons";
import { HEALTH_LABEL, SENSOR_LABEL, fixed, reasonText } from "../labels";
import { post } from "../live";
import type { Sensor, Snapshot } from "../types";
import { SENSORS } from "../types";

const KEY_STATS: Record<Sensor, [string, string, number][]> = {
  camera: [["brightness", "brightness", 0], ["sharpness", "sharpness", 2], ["fps", "frames/s", 1]],
  microphone: [["level_dbfs", "level dBFS", 0], ["noise_floor_dbfs", "noise floor", 0], ["clipped_fraction", "clipped", 3]],
  phone: [["rate_hz", "samples/s", 0], ["lag_s", "delay s", 2], ["accel_magnitude", "accel m/s²", 1]],
};

function SensorCard({ sensor, snapshot, readOnly }: { sensor: Sensor; snapshot: Snapshot; readOnly: boolean }) {
  const health = snapshot.health[sensor];
  const active = snapshot.failures[sensor];
  const reliability = snapshot.scene?.reliability?.[sensor];
  const [error, setError] = useState<string | null>(null);
  const toggle = async (kind: string) => {
    setError(null);
    try {
      await post("/api/failure", { sensor, kind: active === kind ? null : kind });
    } catch (e) {
      setError((e as Error).message);
    }
  };
  return (
    <div className={`sensor-card ${health.status}`}>
      <div className="sensor-head">
        <SensorIcon sensor={sensor} size={18} />
        <span className="sensor-name">{SENSOR_LABEL[sensor]}</span>
        <span className={`health-pill ${health.status}`}>{HEALTH_LABEL[health.status]}</span>
      </div>
      <div className="sensor-reason">{health.reasons.length ? reasonText(health.reasons) : snapshot.enabled[sensor] ? "working normally" : "turned off"}</div>
      {reliability && (
        <div
          className="reliability-meter"
          title={`Evidence weight ${Math.round(reliability.weight * 100)}%: health ${Math.round(reliability.health * 100)}% × trust ${Math.round(reliability.trust * 100)}% (trust rebuilds over 2 s after a recovery)`}
        >
          <span>counts as evidence</span>
          <i>
            <b className={health.status} style={{ width: `${reliability.weight * 100}%` }} />
          </i>
          <em>{Math.round(reliability.weight * 100)}%</em>
          {reliability.trust < 0.999 && <small>rebuilding trust</small>}
        </div>
      )}
      <div className="sensor-stats">
        {KEY_STATS[sensor].map(([key, label, digits]) => (
          <div key={key}>
            <span>{label}</span>
            <b>{fixed(health.stats?.[key] ?? null, digits)}</b>
          </div>
        ))}
      </div>
      <div className="break-row">
        <span className="break-label">{readOnly ? "Failure:" : "Break it:"}</span>
        {snapshot.failure_kinds[sensor].map((kind) => (
          <button
            key={kind}
            type="button"
            className={active === kind ? "break on" : "break"}
            onClick={() => toggle(kind)}
            disabled={readOnly}
            title={readOnly ? "In the replay, sensors fail when the script says so" : `Simulate a ${kind}`}
          >
            {kind}
          </button>
        ))}
      </div>
      {error && <div className="error">{error}</div>}
    </div>
  );
}

export function SensorPanel({ snapshot, readOnly = false }: { snapshot: Snapshot; readOnly?: boolean }) {
  return (
    <section className="panel">
      <h2>Sensor health</h2>
      <div className="sensor-list">
        {SENSORS.map((s) => (
          <SensorCard key={s} sensor={s} snapshot={snapshot} readOnly={readOnly} />
        ))}
      </div>
    </section>
  );
}
