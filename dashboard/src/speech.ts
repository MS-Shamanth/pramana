// Spoken output (P1 #1): the browser's built-in speech reads out what changed and how it is known.
// Nothing leaves the laptop: the voice comes from the operating system through speechSynthesis.

import { useEffect, useRef, useState } from "react";
import { SENSOR_LABEL, valueLabel } from "./labels";
import type { FactStatus, HealthStatus, Revalidation, Snapshot } from "./types";
import { SENSORS } from "./types";

const SETTLE_S = 2.0; // wait this long after a sensor change, so the facts have settled
const STORAGE_KEY = "pramana.speak";
const CAPTION_EVENT = "pramana-say";
const CAPTION_S = 7;

/** The sentence Pramana spoke last, for a caption; cleared a few seconds later. */
export function useCaption(): string | null {
  const [text, setText] = useState<string | null>(null);
  useEffect(() => {
    let timer = 0;
    const onSay = (e: Event) => {
      setText((e as CustomEvent<string>).detail);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setText(null), CAPTION_S * 1000);
    };
    window.addEventListener(CAPTION_EVENT, onSay);
    return () => {
      window.removeEventListener(CAPTION_EVENT, onSay);
      window.clearTimeout(timer);
    };
  }, []);
  return text;
}

export const speechAvailable = typeof window !== "undefined" && "speechSynthesis" in window;

function pickVoice(): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices().filter((v) => v.lang.startsWith("en"));
  const local = voices.filter((v) => v.localService);
  for (const lang of ["en-IN", "en-GB", "en-US"]) {
    const v = local.find((x) => x.lang === lang) ?? voices.find((x) => x.lang === lang);
    if (v) return v;
  }
  return local[0] ?? voices[0] ?? null;
}

/** Speak a sentence now, after anything already queued; it is also shown as a caption. */
export function say(text: string): void {
  if (!speechAvailable || !text.trim()) return;
  window.dispatchEvent(new CustomEvent<string>(CAPTION_EVENT, { detail: text }));
  const utterance = new SpeechSynthesisUtterance(text);
  const voice = pickVoice();
  if (voice) {
    utterance.voice = voice;
    utterance.lang = voice.lang;
  }
  utterance.rate = 1.05;
  window.speechSynthesis.speak(utterance);
}

/** On/off switch for spoken output, remembered by the browser. */
export function useSpeakSetting(): [boolean, (on: boolean) => void] {
  // ?speak=1 in the address turns it on (browsers still need a click before the voice plays)
  const [on, setOn] = useState(
    () =>
      speechAvailable &&
      (new URLSearchParams(window.location.search).get("speak") === "1" || localStorage.getItem(STORAGE_KEY) === "1"),
  );
  const update = (value: boolean) => {
    setOn(value);
    localStorage.setItem(STORAGE_KEY, value ? "1" : "0");
    if (!value) window.speechSynthesis?.cancel();
    else say("Spoken updates on.");
  };
  return [on, update];
}

const HEALTH_WORDS: Record<HealthStatus, string> = { OK: "is back", DEGRADED: "is degraded", FAILED: "failed" };
const STATUS_ORDER: FactStatus[] = ["observed", "inferred", "remembered", "unknown"];
const STATUS_INTRO: Record<FactStatus, string> = {
  observed: "Observed again",
  inferred: "Now inferred",
  remembered: "Now remembered",
  unknown: "Now unknown",
};

interface Pending {
  t: number;
  changes: { sensor: string; status: HealthStatus; reasons: string[] }[];
  factsBefore: Record<string, FactStatus>;
}

function list(items: string[]): string {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}

/** Turn a settled sensor change into one short spoken summary. */
export function describeChange(p: Pending, snapshot: Snapshot): string {
  const parts = p.changes.map((c) => {
    const reason = c.status !== "OK" && c.reasons.length ? `: ${c.reasons[0].replaceAll("_", " ")}` : "";
    return `${SENSOR_LABEL[c.sensor as keyof typeof SENSOR_LABEL] ?? c.sensor} ${HEALTH_WORDS[c.status]}${reason}.`;
  });
  const moved: Partial<Record<FactStatus, string[]>> = {};
  for (const f of snapshot.scene?.facts ?? []) {
    const before = p.factsBefore[f.key];
    if (!before || before === f.status) continue;
    (moved[f.status] ??= []).push(f.status === "unknown" ? f.title.toLowerCase() : valueLabel(f.key, f.value).toLowerCase());
  }
  for (const status of STATUS_ORDER) {
    const items = moved[status];
    if (items?.length) parts.push(`${STATUS_INTRO[status]}: ${list(items)}.`);
  }
  return parts.join(" ");
}

/** Reads out sensor failures and recoveries, how the facts changed, and recovery checks. */
export function useSpokenUpdates(snapshot: Snapshot | null, enabled: boolean): void {
  const last = useRef<{ health: Record<string, HealthStatus>; facts: Record<string, FactStatus> } | null>(null);
  const pending = useRef<Pending | null>(null);
  const seenChecks = useRef(new Set<string>());
  const heldChecks = useRef<string[]>([]);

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
    if (!previous || !enabled) {
      pending.current = null;
      heldChecks.current = [];
      return;
    }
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
    heldChecks.current.push(...newChecks.map(checkSentence));
    if (pending.current && snapshot.t - pending.current.t >= SETTLE_S) {
      say(describeChange(pending.current, snapshot));
      pending.current = null;
    }
    if (!pending.current && heldChecks.current.length) {
      say(heldChecks.current.join(" ")); // after the sensor summary they belong to
      heldChecks.current = [];
    }
  }, [snapshot, enabled]);
}

function checkSentence(r: Revalidation): string {
  const observed = valueLabel(r.state, r.observed).toLowerCase();
  if (r.confirmed) return `Confirmed: ${observed}.`;
  return `Corrected: it was ${r.claimed_status} as ${valueLabel(r.state, r.claimed).toLowerCase()}, now observed ${observed}.`;
}
