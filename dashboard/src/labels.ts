import type { FactStatus, HealthStatus, Sensor } from "./types";

export const SENSOR_LABEL: Record<Sensor, string> = { camera: "Camera", microphone: "Microphone", phone: "Phone motion" };

const VALUE_LABEL: Record<string, Record<string, string>> = {
  at_desk: { yes: "At the desk", no: "Away from the desk" },
  typing: { yes: "Typing", no: "Not typing" },
  speaking: { yes: "Someone speaking", no: "Quiet" },
  movement: { still: "Sitting still", moving: "Moving", walking: "Walking" },
  other_person: { yes: "Someone else here", no: "Alone" },
  door: { yes: "Door or knock", no: "No door or knock" },
};

export function valueLabel(key: string, value: string): string {
  return VALUE_LABEL[key]?.[value] ?? value;
}

export const STATUS_LABEL: Record<FactStatus, string> = {
  observed: "Observed",
  inferred: "Inferred",
  remembered: "Remembered",
  unknown: "Unknown",
};

export const STATUS_HELP: Record<FactStatus, string> = {
  observed: "A healthy sensor that measures this directly supports it right now.",
  inferred: "Only indirect evidence from other sensors supports it.",
  remembered: "No sensor supports it now; this is what was last known, fading over time.",
  unknown: "Not enough evidence to say.",
};

export const HEALTH_LABEL: Record<HealthStatus, string> = { OK: "OK", DEGRADED: "Degraded", FAILED: "Failed" };

export function reasonText(reasons: string[]): string {
  return reasons.map((r) => r.replaceAll("_", " ")).join(", ");
}

export function seconds(s: number | null | undefined): string {
  if (s === null || s === undefined) return "–";
  if (s < 60) return `${Math.round(s)} s`;
  return `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
}

export function fixed(v: number | null | undefined, digits = 2): string {
  return v === null || v === undefined || Number.isNaN(v) ? "–" : v.toFixed(digits);
}
