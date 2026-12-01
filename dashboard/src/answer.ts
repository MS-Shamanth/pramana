// Answers from the facts' own statements, without a language model (the replay's Ask Pramana).
// The same rule as pramana.agent.fallback_answer: pick the facts the question mentions.

import type { Snapshot } from "./types";
import { SENSORS } from "./types";

const KEYWORDS: Record<string, string[]> = {
  at_desk: ["desk", "here", "sitting", "seat", "present", "away", "see me"],
  typing: ["typing", "type", "keyboard"],
  speaking: ["speak", "talk", "speech", "voice", "hear"],
  movement: ["moving", "move", "walk", "still"],
  other_person: ["someone", "anyone", "person", "people", "visitor", "else"],
  door: ["door", "knock"],
};

export function answerFromFacts(question: string, snapshot: Snapshot): string {
  const q = question.toLowerCase();
  const facts = snapshot.scene?.facts ?? [];
  if (/(sensor|working|camera|microphone|mic|phone)/.test(q) && !/(see me|hear me)/.test(q)) {
    const parts = SENSORS.map((s) => {
      const h = snapshot.health[s];
      const reasons = h.reasons.length ? ` (${h.reasons.join(", ").replaceAll("_", " ")})` : "";
      return `${s} ${h.status === "OK" ? "is working" : h.status === "DEGRADED" ? "is degraded" : "has failed"}${reasons}`;
    });
    return `The ${parts.join(", the ")}.`;
  }
  let chosen = facts.filter((f) => (KEYWORDS[f.key] ?? []).some((k) => q.includes(k)));
  if (!chosen.length) chosen = facts.slice(0, 3);
  const lines = chosen.map((f) => f.statement);
  const failed = SENSORS.filter((s) => snapshot.health[s].status === "FAILED");
  if (failed.length && !lines.join(" ").toLowerCase().includes("fail")) lines.push(`Currently failed: ${failed.join(", ")}.`);
  return lines.join(" ");
}
