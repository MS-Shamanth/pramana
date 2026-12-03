// Replay mode: plays a file written by `pramana export-replay` through the same dashboard, so
// Pramana can be watched without the laptop, sensors or a server (for example on GitHub Pages).

import { useEffect, useMemo, useRef, useState } from "react";
import type { Audio, Fact, HealthStatus, HistoryPoint, Motion, Revalidation, Sensor, Snapshot, Vision } from "./types";
import { SENSORS } from "./types";

interface ReplayFrame {
  t: number;
  health: Record<Sensor, { status: HealthStatus; reasons: string[]; stats?: Record<string, number | null> }>;
  failures: Record<Sensor, string | null>;
  facts: Fact[];
  revalidations: Revalidation[];
  reliability?: Snapshot["scene"]["reliability"];
  scoreboard?: Snapshot["scene"]["scoreboard"];
  vision: Vision | null;
  audio: Omit<Audio, "t"> | null;
  motion: Omit<Motion, "t"> | null;
}

export interface ReplayStep {
  t: number;
  id: string;
  text: string;
}

export interface ReplayFile {
  meta: { name: string; protocol: string | null; synthetic: boolean; dt: number; duration: number; note: string };
  steps: ReplayStep[];
  frames: ReplayFrame[];
}

/** The replay to play: `?replay=<name>` in the address, or the build's default (VITE_REPLAY). */
export function replayName(): string | null {
  const asked = new URLSearchParams(window.location.search).get("replay");
  if (asked && /^[\w-]{1,60}$/.test(asked)) return asked;
  const built = import.meta.env.VITE_REPLAY as string | undefined;
  return built && /^[\w-]{1,60}$/.test(built) ? built : null;
}

const FAILURE_KINDS: Record<Sensor, string[]> = {
  camera: ["blackout", "freeze", "blur", "dim", "noise", "dropout"],
  microphone: ["silence", "noise", "clip", "dropout"],
  phone: ["dropout", "freeze", "noise", "delay"],
};

function toSnapshot(frame: ReplayFrame): Snapshot {
  const health = {} as Snapshot["health"];
  for (const s of SENSORS) {
    const h = frame.health[s];
    health[s] = { status: h.status, reasons: h.reasons, since: 0, stats: h.stats ?? {} };
  }
  return {
    t: frame.t,
    enabled: { camera: true, microphone: true, phone: true },
    health,
    vision: frame.vision ? { ...frame.vision, latency_ms: null } : null,
    audio: frame.audio ? { t: frame.t, ...frame.audio } : null,
    motion: frame.motion ? ({ t: frame.t, ...frame.motion } as Motion) : null,
    scene: { facts: frame.facts, revalidations: frame.revalidations, models: "starting", reliability: frame.reliability, scoreboard: frame.scoreboard },
    failures: frame.failures,
    failure_kinds: FAILURE_KINDS,
    phone: null,
    recording: null,
    frames_dropped: 0,
    assistant: { model: "facts", state: "unavailable", detail: "replay" },
    voice: null,
  };
}

function toPoint(frame: ReplayFrame): HistoryPoint {
  const facts: HistoryPoint["facts"] = {};
  for (const f of frame.facts) facts[f.key] = { status: f.status, value: f.value, p: f.probability, pv: f.probabilities, ev: f.evidence.map((e) => [e.sensor, e.ll ?? []]) };
  return {
    t: frame.t,
    health: { camera: frame.health.camera.status, microphone: frame.health.microphone.status, phone: frame.health.phone.status },
    facts,
  };
}

export interface ReplayControls {
  file: ReplayFile;
  index: number;
  playing: boolean;
  speed: number;
  step: ReplayStep | null;
  stepNumber: number;
  play: (on: boolean) => void;
  seek: (index: number) => void;
  setSpeed: (speed: number) => void;
}

/** Plays a replay file in real time (or faster), as if it came from a running Pramana. */
export function useReplay(name: string) {
  // ?t=<seconds> starts at that moment, ?paused=1 starts paused (links and screenshots)
  const params = new URLSearchParams(window.location.search);
  const startS = Number(params.get("t") ?? 0) || 0;
  const [file, setFile] = useState<ReplayFile | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(params.get("paused") !== "1");
  const [speed, setSpeed] = useState(1);
  const timer = useRef<number | null>(null);

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}replay/${name}.json`)
      .then((r) => {
        if (!r.ok) throw new Error(`replay "${name}" not found`);
        return r.json() as Promise<ReplayFile>;
      })
      .then((f) => {
        setFile(f);
        setIndex(Math.max(0, Math.min(Math.round(startS / f.meta.dt) - 1, f.frames.length - 1)));
      })
      .catch((e: Error) => setError(e.message));
  }, [name, startS]);

  useEffect(() => {
    if (!file || !playing) return;
    timer.current = window.setInterval(() => {
      setIndex((i) => {
        if (i + 1 >= file.frames.length) {
          setPlaying(false);
          return i;
        }
        return i + 1;
      });
    }, (file.meta.dt * 1000) / speed);
    return () => {
      if (timer.current !== null) window.clearInterval(timer.current);
    };
  }, [file, playing, speed]);

  const points = useMemo(() => file?.frames.map(toPoint) ?? [], [file]);
  const frame = file?.frames[Math.min(index, file.frames.length - 1)];
  const snapshot = useMemo(() => (frame ? toSnapshot(frame) : null), [frame]);
  const history = useMemo(() => {
    if (!frame) return [];
    return points.filter((p) => p.t <= frame.t && p.t > frame.t - 120);
  }, [points, frame]);

  let step: ReplayStep | null = null;
  let stepNumber = 0;
  if (file && frame) {
    file.steps.forEach((s, i) => {
      if (s.t <= frame.t) {
        step = s;
        stepNumber = i + 1;
      }
    });
  }

  const controls: ReplayControls | null = file
    ? {
        file,
        index,
        playing,
        speed,
        step,
        stepNumber,
        play: (on) => {
          if (on && index + 1 >= file.frames.length) setIndex(0); // play again from the start
          setPlaying(on);
        },
        seek: (i) => setIndex(Math.max(0, Math.min(i, file.frames.length - 1))),
        setSpeed,
      }
    : null;
  return { snapshot, history, controls, error };
}
