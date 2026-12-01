// Notifications and spoken answers.
//
// What changes on its own (a sensor failing or coming back, facts changing how they are known,
// recovery checks) is shown as a short notification and never spoken. Only answers to a question
// are spoken: by ElevenLabs through the laptop (/api/speak, which keeps the key), or by the
// browser's own voice when that is unavailable, for example in a replay.

import { useEffect, useRef, useState } from "react";
import { SENSOR_LABEL, valueLabel } from "./labels";
import type { FactStatus, HealthStatus, Revalidation, Snapshot } from "./types";
import { SENSORS } from "./types";

const SETTLE_S = 2.0; // wait this long after a sensor change, so the facts have settled
const NOTE_EVENT = "pramana-note";
const NOTE_S = 6;
const MAX_NOTES = 3;
const VOICE_KEY = "pramana.voice-answers";

export type Tone = "fail" | "back" | "check" | "corrected";

export interface Note {
  id: number;
  title: string;
  detail: string;
  tone: Tone;
}

let nextId = 1;
function notify(title: string, detail: string, tone: Tone): void {
  window.dispatchEvent(new CustomEvent<Note>(NOTE_EVENT, { detail: { id: nextId++, title, detail, tone } }));
}

/** The notifications on screen; each leaves by itself after a few seconds. */
export function useNotes(): [Note[], (id: number) => void] {
  const [notes, setNotes] = useState<Note[]>([]);
  useEffect(() => {
    const timers: number[] = [];
    const onNote = (e: Event) => {
      const note = (e as CustomEvent<Note>).detail;
      setNotes((all) => [...all, note].slice(-MAX_NOTES));
      timers.push(window.setTimeout(() => setNotes((all) => all.filter((n) => n.id !== note.id)), NOTE_S * 1000));
    };
    window.addEventListener(NOTE_EVENT, onNote);
    return () => {
      window.removeEventListener(NOTE_EVENT, onNote);
      timers.forEach((t) => window.clearTimeout(t));
    };
  }, []);
  return [notes, (id) => setNotes((all) => all.filter((n) => n.id !== id))];
}

// ----- spoken answers --------------------------------------------------------------------
let current: HTMLAudioElement | null = null;

/** Stop any answer being spoken (before listening, so Pramana does not hear itself). */
export function stopSpeaking(): void {
  current?.pause();
  current = null;
  window.speechSynthesis?.cancel();
}

function browserVoice(text: string): void {
  if (!("speechSynthesis" in window)) return;
  const utterance = new SpeechSynthesisUtterance(text);
  const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.startsWith("en"));
  const voice = voices.find((v) => v.lang === "en-IN") ?? voices.find((v) => v.lang === "en-GB") ?? voices[0];
  if (voice) utterance.voice = voice;
  window.speechSynthesis.speak(utterance);
}

/** Speak an answer. Returns which voice was used, for the answer's footnote. */
export async function speakAnswer(text: string, cloud = true): Promise<"elevenlabs" | "browser"> {
  stopSpeaking();
  if (cloud) {
    try {
      const r = await fetch("/api/speak", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (r.ok) {
        const url = URL.createObjectURL(await r.blob());
        const audio = new Audio(url);
        audio.onended = () => URL.revokeObjectURL(url);
        current = audio;
        await audio.play();
        return "elevenlabs";
      }
    } catch {
      /* fall back to the browser's voice */
    }
  }
  browserVoice(text);
  return "browser";
}

/** On or off for spoken answers, remembered by the browser (on unless turned off). */
export function useVoiceAnswers(): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState(() => localStorage.getItem(VOICE_KEY) !== "0");
  return [
    on,
    (value: boolean) => {
      setOn(value);
      localStorage.setItem(VOICE_KEY, value ? "1" : "0");
      if (!value) stopSpeaking();
    },
  ];
}

// ----- notifications from the live state ---------------------------------------------------
const STATUS_INTRO: Record<FactStatus, string> = {
  observed: "Observed again",
  inferred: "Now inferred",
  remembered: "Now remembered",
  unknown: "Now unknown",
};
const STATUS_ORDER: FactStatus[] = ["inferred", "remembered", "unknown", "observed"];

interface Pending {
  t: number;
  changes: { sensor: string; status: HealthStatus; reasons: string[] }[];
  factsBefore: Record<string, FactStatus>;
}

function list(items: string[]): string {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

function sensorNote(p: Pending, snapshot: Snapshot): void {
  const failed = p.changes.filter((c) => c.status !== "OK");
  const label = (s: string) => SENSOR_LABEL[s as keyof typeof SENSOR_LABEL] ?? s;
  const title = p.changes
    .map((c) => `${label(c.sensor)} ${c.status === "OK" ? "is back" : c.status === "FAILED" ? "failed" : "degraded"}`)
    .join(", ");
  const moved: Partial<Record<FactStatus, string[]>> = {};
  for (const f of snapshot.scene?.facts ?? []) {
    const before = p.factsBefore[f.key];
    if (!before || before === f.status) continue;
    (moved[f.status] ??= []).push(f.status === "unknown" ? f.title.toLowerCase() : valueLabel(f.key, f.value).toLowerCase());
  }
  const parts = STATUS_ORDER.filter((s) => moved[s]?.length).map((s) => `${STATUS_INTRO[s]}: ${list(moved[s]!)}`);
  const reason = failed[0]?.reasons.length ? failed[0].reasons.join(", ").replaceAll("_", " ") : "";
  const detail = [reason && `${reason[0].toUpperCase()}${reason.slice(1)}`, ...parts].filter(Boolean).join(". ");
  notify(title, detail, failed.length ? "fail" : "back");
}

function checkNote(r: Revalidation): void {
  const observed = valueLabel(r.state, r.observed).toLowerCase();
  if (r.confirmed) notify(`Confirmed: ${r.title.toLowerCase()}`, `It was ${r.claimed_status}, and the returning sensor sees ${observed}`, "check");
  else notify(`Corrected: ${r.title.toLowerCase()}`, `It was ${r.claimed_status} as ${valueLabel(r.state, r.claimed).toLowerCase()}, the returning sensor sees ${observed}`, "corrected");
}

/** Turns sensor changes and recovery checks into notifications (silent). */
export function useNotifications(snapshot: Snapshot | null): void {
  const last = useRef<{ health: Record<string, HealthStatus>; facts: Record<string, FactStatus> } | null>(null);
  const pending = useRef<Pending | null>(null);
  const seenChecks = useRef(new Set<string>());
  const heldChecks = useRef<Revalidation[]>([]);

  useEffect(() => {
    if (!snapshot) return;
    const health: Record<string, HealthStatus> = {};
    for (const s of SENSORS) health[s] = snapshot.health[s].status;
    const facts: Record<string, FactStatus> = {};
    for (const f of snapshot.scene?.facts ?? []) facts[f.key] = f.status;
    const newChecks = (snapshot.scene?.revalidations ?? []).filter((r) => !seenChecks.current.has(`${r.state}@${r.t}`));
    for (const r of newChecks) seenChecks.current.add(`${r.state}@${r.t}`);
    const previous = last.current;
    last.current = { health, facts };
    if (!previous) return; // the first state is not a change
    if (snapshot.t < (pending.current?.t ?? -Infinity)) pending.current = null; // timeline restarted

    for (const s of SENSORS) {
      if (health[s] === previous.health[s]) continue;
      const change = { sensor: s, status: health[s], reasons: snapshot.health[s].reasons };
      if (pending.current) {
        pending.current.changes = pending.current.changes.filter((c) => c.sensor !== s).concat(change);
      } else {
        pending.current = { t: snapshot.t, changes: [change], factsBefore: previous.facts };
      }
    }
    heldChecks.current.push(...newChecks);
    if (pending.current && snapshot.t - pending.current.t >= SETTLE_S) {
      sensorNote(pending.current, snapshot);
      pending.current = null;
    }
    if (!pending.current && heldChecks.current.length) {
      // several checks after one recovery become one notification
      const checks = heldChecks.current;
      heldChecks.current = [];
      const wrong = checks.filter((r) => !r.confirmed);
      if (checks.length === 1) checkNote(checks[0]);
      else if (!wrong.length) notify("Recovery checked", `Confirmed: ${list(checks.map((r) => r.title.toLowerCase()))}`, "check");
      else
        notify(
          `Recovery checked, ${wrong.length} corrected`,
          `Corrected: ${list(wrong.map((r) => r.title.toLowerCase()))}. Confirmed: ${list(checks.filter((r) => r.confirmed).map((r) => r.title.toLowerCase())) || "none"}`,
          "corrected",
        );
    }
  }, [snapshot]);
}
