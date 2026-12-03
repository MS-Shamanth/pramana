import { useEffect, useRef, useState } from "react";
import type { HistoryPoint, Snapshot } from "./types";

const HISTORY_S = 120;

/** Live state from /ws/state, plus the last two minutes of history for the timeline. */
export function useLive() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [connected, setConnected] = useState(false);
  const history = useRef<HistoryPoint[]>([]);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retry = 0;
    let stopped = false;

    const remember = (s: Snapshot) => {
      const points = history.current;
      const last = points[points.length - 1];
      if (last && s.t < last.t - 1) points.length = 0; // a recording restarted the timeline
      if (last && s.t - last.t < 0.45) return;
      const facts: HistoryPoint["facts"] = {};
      for (const f of s.scene?.facts ?? []) facts[f.key] = { status: f.status, value: f.value, p: f.probability, pv: f.probabilities, ev: f.evidence.map((e) => [e.sensor, e.ll ?? []]) };
      points.push({
        t: s.t,
        health: { camera: s.health.camera.status, microphone: s.health.microphone.status, phone: s.health.phone.status },
        facts,
      });
      while (points.length && points[0].t < s.t - HISTORY_S) points.shift();
    };

    const seed = async () => {
      // Start the timeline with the server's last two minutes instead of an empty chart.
      try {
        const points = (await (await fetch("/api/history")).json()) as HistoryPoint[];
        if (!Array.isArray(points) || !points.length) return;
        const first = history.current[0]?.t ?? Infinity;
        history.current.unshift(...points.filter((p) => p.t < first - 0.25));
      } catch {
        /* the live stream fills the timeline anyway */
      }
    };

    const connect = () => {
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${scheme}://${location.host}/ws/state`);
      ws.onopen = () => {
        setConnected(true);
        seed();
      };
      ws.onmessage = (event) => {
        const s = JSON.parse(event.data) as Snapshot;
        remember(s);
        setSnapshot(s);
      };
      ws.onclose = () => {
        setConnected(false);
        if (!stopped) retry = window.setTimeout(connect, 1000);
      };
    };
    connect();
    return () => {
      stopped = true;
      window.clearTimeout(retry);
      ws?.close();
    };
  }, []);

  return { snapshot, connected, history: history.current };
}

export async function post(path: string, body: unknown): Promise<unknown> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error((data as { detail?: string }).detail ?? response.statusText);
  return data;
}
