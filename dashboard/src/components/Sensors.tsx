import { useEffect, useRef, useState } from "react";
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

const CALM_S: [number, number] = [8, 16]; // all sensors working between failures
const BROKEN_S: [number, number] = [10, 22]; // how long one failure lasts
const between = ([a, b]: [number, number]) => a + Math.random() * (b - a);

/**
 * Random failures, for demos: one sensor at a time fails in a random way for 10 to 22 s, then
 * all work again for 8 to 16 s. It only switches off failures it switched on itself.
 */
export function ChaosToggle({ snapshot }: { snapshot: Snapshot }) {
  const [on, setOn] = useState(false);
  const [plan, setPlan] = useState<{ text: string; until: number } | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const mine = useRef<{ sensor: Sensor; kind: string } | null>(null);
  const kinds = useRef(snapshot.failure_kinds);
  kinds.current = snapshot.failure_kinds;

  useEffect(() => {
    if (!on) return;
    let timer = 0;
    let stopped = false;
    const clearMine = async () => {
      const m = mine.current;
      mine.current = null;
      if (m) await post("/api/failure", { sensor: m.sensor, kind: null }).catch(() => undefined);
    };
    const calm = () => {
      if (stopped) return;
      const wait = between(CALM_S);
      setPlan({ text: "all sensors working", until: Date.now() + wait * 1000 });
      timer = window.setTimeout(breakOne, wait * 1000);
    };
    const breakOne = async () => {
      if (stopped) return;
      const sensor = SENSORS[Math.floor(Math.random() * SENSORS.length)];
      const options = kinds.current[sensor] ?? [];
      const kind = options[Math.floor(Math.random() * options.length)];
      const span = between(BROKEN_S);
      if (kind) {
        try {
          await post("/api/failure", { sensor, kind });
          mine.current = { sensor, kind };
          setPlan({ text: `${SENSOR_LABEL[sensor].toLowerCase()} ${kind}`, until: Date.now() + span * 1000 });
        } catch {
          /* try again after the next calm spell */
        }
      }
      timer = window.setTimeout(async () => {
        await clearMine();
        calm();
      }, span * 1000);
    };
    calm();
    const tick = window.setInterval(() => setNow(Date.now()), 500);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
      window.clearInterval(tick);
      setPlan(null);
      clearMine();
    };
  }, [on]);

  const left = plan ? Math.max(0, Math.ceil((plan.until - now) / 1000)) : 0;
  return (
    <div className={`chaos${on ? " on" : ""}`}>
      <button type="button" className={on ? "secondary" : "ghost"} onClick={() => setOn((v) => !v)} aria-pressed={on}>
        {on ? "Stop random failures" : "Random failures"}
      </button>
      <span className="muted">
        {on && plan ? (
          <>
            <span className="chaos-now">{plan.text}</span> · {left} s
          </>
        ) : (
          "One sensor at a time fails in a random way, then recovers"
        )}
      </span>
    </div>
  );
}
