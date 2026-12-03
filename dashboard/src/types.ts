// Shape of the live state that `pramana live` streams on /ws/state.

export type Sensor = "camera" | "microphone" | "phone";
export const SENSORS: Sensor[] = ["camera", "microphone", "phone"];

export type HealthStatus = "OK" | "DEGRADED" | "FAILED";
export type FactStatus = "observed" | "inferred" | "remembered" | "unknown";

export interface Health {
  status: HealthStatus;
  reasons: string[];
  since: number;
  stats: Record<string, number | null>;
}

export interface EvidenceItem {
  sensor: Sensor;
  text: string;
  weight: number; // how much it counts now: sensor health x trust x the new share of its window
  strength: number; // weighted log-likelihood ratio between the values
  supports?: boolean; // points to the fact's current value (false: the other way)
  ll?: number[]; // weighted log-likelihood per value, in the order of Fact.probabilities
}

export interface Fact {
  key: string;
  title: string;
  value: string;
  probability: number;
  probabilities: Record<string, number>;
  interval: [number, number];
  status: FactStatus;
  statement: string;
  evidence: EvidenceItem[];
  unavailable: Sensor[]; // failed sensors that would inform this fact
  silent: Sensor[]; // working sensors with nothing relevant to say right now
  since: number;
  last_observed: number | null;
}

export interface Revalidation {
  t: number;
  state: string;
  title: string;
  claimed: string;
  claimed_status: string;
  observed: string;
  confirmed: boolean;
  kept?: string | null; // what keeping the failed sensor's last reading would have said
  kept_right?: boolean | null;
  outage_s: number;
}

export interface Vision {
  n: number;
  primary: number | null;
  // Replays only: boxes and keypoints ([x, y, confidence], relative to the image size).
  persons?: { id: number | null; box: [number, number, number, number] | null; kp: [number, number, number][] | null }[];
  face_visible?: boolean;
  facing_camera?: boolean | null;
  hands_low?: boolean | null;
  hand_near_face?: boolean | null;
  motion?: number | null;
  latency_ms?: number | null;
}

export interface Audio {
  t: number;
  groups: Record<string, number>;
  top: [string, number][];
  level_dbfs?: number | null;
  latency_ms?: number | null;
}

export interface Motion {
  t: number;
  movement: "still" | "moving" | "walking";
  carried: boolean | null;
  lin_rms: number;
  rot_rms: number | null;
  step_hz: number | null;
  rhythm: number;
  steps: number;
  tilt_deg: number | null;
  rate_hz: number | null;
}

export interface PhoneInfo {
  connected: boolean;
  clock_offset_ms: number | null;
  round_trip_ms: number | null;
  received: number;
  sequence_gaps: number;
  url: string | null;
  device: { diag?: { source?: string | null; permissions?: Record<string, string> } };
}

export interface Snapshot {
  t: number;
  enabled: Record<Sensor, boolean>;
  health: Record<Sensor, Health>;
  vision: Vision | null;
  audio: Audio | null;
  motion: Motion | null;
  scene: {
    facts: Fact[];
    revalidations: Revalidation[];
    models?: string;
    // how much each sensor's evidence counts now: health weight x trust after a recovery
    reliability?: Partial<Record<Sensor, { weight: number; health: number; trust: number }>>;
    scoreboard?: Scoreboard;
  };
  failures: Record<Sensor, string | null>;
  failure_kinds: Record<Sensor, string[]>;
  phone: PhoneInfo | null;
  recording: { dir: string; elapsed_s: number; counts: Record<string, number> } | null;
  frames_dropped: number;
  assistant?: Assistant;
  voice?: VoiceInfo | null;
  tts?: { provider: "elevenlabs" | "browser"; model: string };
  step?: { protocol: string; id: string; text: string; t: number; seconds: number; number: number; of: number } | null;
}

/** Spoken questions: Whisper on this laptop, fed by Pramana's own microphone stream. */
export interface VoiceInfo {
  state: "not loaded" | "loading" | "ready" | "unavailable";
  detail: string;
  listening: boolean;
  model: string;
}

/** The local language model behind Ask Pramana. */
export interface Assistant {
  model: string;
  state: "unknown" | "loading" | "ready" | "unavailable";
  detail: string;
}

/** Every recovery check so far, scored for Pramana and for keeping the last reading. */
export interface Scoreboard {
  pramana: { right: number; wrong: number; cannot_tell: number };
  last_reading: { right: number; wrong: number };
}
export interface HistoryPoint {
  t: number;
  health: Record<Sensor, HealthStatus>;
  facts: Record<string, TracePoint>;
}
export interface TracePoint {
  status: FactStatus;
  value: string;
  p: number;
  pv?: Record<string, number>; // probability of every value
  ev?: [Sensor, number[]][]; // each sensor's weighted log-likelihood per value
}
