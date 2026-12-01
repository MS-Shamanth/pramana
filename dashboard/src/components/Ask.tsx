import { useEffect, useRef, useState } from "react";
import { answerFromFacts } from "../answer";
import { SensorIcon, SpeakerIcon } from "../icons";
import { post } from "../live";
import { speakAnswer, stopSpeaking, useVoiceAnswers } from "../speech";
import type { Assistant, Snapshot, VoiceInfo } from "../types";

interface Answer {
  answer: string;
  source: string;
  note?: string;
  rejected?: string;
  problems?: string[];
  seconds?: number;
  question?: string;
  heard_s?: number;
  spoken?: boolean;
  voice?: "elevenlabs" | "browser";
}

const EXAMPLES = ["Can you see me?", "Am I typing?", "Did anyone come in?", "Which sensors are working?"];
const MAX_LISTEN_S = 10;

function modelLine(assistant: Assistant | undefined): { text: string; tone: string } {
  const name = assistant?.model ?? "language model";
  switch (assistant?.state) {
    case "ready":
      return { text: `${name} on this laptop, ready`, tone: "ok" };
    case "loading":
      return { text: `loading ${name}… (about a minute the first time)`, tone: "warn" };
    case "unavailable":
      return { text: "no language model: answers come from the facts' own statements", tone: "muted" };
    default:
      return { text: `${name} through Ollama`, tone: "muted" };
  }
}

/** Ask Pramana a question, typed or spoken; it answers only from its current facts. */
export function Ask({
  assistant,
  voice,
  tts,
  offline,
}: {
  assistant?: Assistant;
  voice?: VoiceInfo | null;
  tts?: { provider: "elevenlabs" | "browser"; model: string };
  offline?: () => Snapshot; // replay: answer in the browser from this snapshot's statements
}) {
  const [voiceAnswers, setVoiceAnswers] = useVoiceAnswers();
  const cloudVoice = !offline && tts?.provider === "elevenlabs";
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState<null | "thinking" | "listening" | "transcribing">(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [listenedS, setListenedS] = useState(0);
  const timer = useRef<number | null>(null);

  const show = (reply: Answer, spoken: boolean) => {
    setAnswer({ ...reply, spoken });
    if (voiceAnswers && reply.answer) {
      speakAnswer(reply.answer, cloudVoice).then((used) => setAnswer((a) => (a && a.answer === reply.answer ? { ...a, voice: used } : a)));
    }
  };

  const submit = async (q: string) => {
    if (!q.trim() || busy) return;
    setError(null);
    if (offline) {
      show({ answer: answerFromFacts(q, offline()), source: "facts", question: q }, false);
      return;
    }
    setBusy("thinking");
    try {
      show({ ...((await post("/api/ask", { question: q })) as Answer), question: q }, false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const clearTimer = () => {
    if (timer.current !== null) window.clearInterval(timer.current);
    timer.current = null;
  };

  const stopListening = async () => {
    clearTimer();
    setBusy("transcribing");
    try {
      const reply = (await post("/api/listen", { action: "stop" })) as Answer;
      if (reply.question) setQuestion(reply.question);
      show(reply, true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const startListening = async () => {
    setError(null);
    try {
      await post("/api/listen", { action: "start" });
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    stopSpeaking(); // do not transcribe Pramana's own voice
    setBusy("listening");
    setListenedS(0);
    const began = Date.now();
    timer.current = window.setInterval(() => setListenedS((Date.now() - began) / 1000), 200);
  };

  useEffect(() => {
    if (busy === "listening" && listenedS >= MAX_LISTEN_S) stopListening();
  });
  useEffect(() => clearTimer, []);

  const model = offline
    ? { text: "replay: answers come from the facts' own statements (live, Gemma 4 answers on the laptop)", tone: "muted" }
    : modelLine(assistant);
  const voiceTitle = !voice
    ? "The microphone is switched off"
    : voice.state === "unavailable"
      ? `Voice input unavailable: ${voice.detail}`
      : `Speak your question; ${voice.model} turns it into text on this laptop, through Pramana's own microphone`;
  return (
    <section className="card ask">
      <header className="block-head">
        <h2>Ask Pramana</h2>
        <span className="muted">answers only from these facts</span>
        <button
          type="button"
          className={voiceAnswers ? "ghost small on" : "ghost small"}
          aria-pressed={voiceAnswers}
          onClick={() => setVoiceAnswers(!voiceAnswers)}
          title={
            cloudVoice
              ? "Speak answers with the ElevenLabs voice (only the answer's text is sent)"
              : "Speak answers with the browser's voice. Add an ElevenLabs key in .env for a better voice"
          }
        >
          <SpeakerIcon on={voiceAnswers} size={14} />
          {voiceAnswers ? "Voice on" : "Voice off"}
        </button>
      </header>
      <p className={`model-line ${model.tone}`}>
        <span className={`dot ${model.tone === "ok" ? "OK" : model.tone === "warn" ? "DEGRADED" : ""}`} />
        {model.text}
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(question);
        }}
      >
        <input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask about the room…" aria-label="Question" />
        {!offline && <button
          type="button"
          className={busy === "listening" ? "mic on" : "mic"}
          title={voiceTitle}
          aria-label={busy === "listening" ? "Stop and answer" : "Ask by voice"}
          disabled={!voice || voice.state === "unavailable" || (busy !== null && busy !== "listening")}
          onClick={() => (busy === "listening" ? stopListening() : startListening())}
        >
          {busy === "listening" ? `■ ${Math.floor(listenedS)} s` : <SensorIcon sensor="microphone" size={17} />}
        </button>}
        <button type="submit" className="primary" disabled={busy !== null}>
          {busy === "thinking" ? "Thinking" : busy === "transcribing" ? "Listening back" : "Ask"}
        </button>
      </form>
      {busy === "listening" && <p className="listening">Listening. Click ■ when you have finished your question</p>}
      <div className="examples">
        {EXAMPLES.map((q) => (
          <button key={q} type="button" className="suggestion" disabled={busy !== null} onClick={() => { setQuestion(q); submit(q); }}>
            {q}
          </button>
        ))}
      </div>
      {error && <div className="error">{error}</div>}
      {answer && (
        <div className="answer" key={`${answer.question}-${answer.answer}`}>
          {answer.question && (
            <p className="asked">
              {answer.spoken ? "Heard: " : ""}“{answer.question}”
            </p>
          )}
          <p>{answer.answer}</p>
          <span className="tag">
            {answer.source === "facts"
              ? "from the facts' statements"
              : answer.source === "voice"
                ? "voice input"
                : `from ${answer.source}, checked against the facts`}
            {answer.heard_s !== undefined && ` · heard in ${answer.heard_s.toFixed(1)} s`}
            {answer.seconds !== undefined && ` · answered in ${answer.seconds.toFixed(1)} s`}
            {answer.voice && ` · spoken by ${answer.voice === "elevenlabs" ? "ElevenLabs" : "the browser"}`}
          </span>
          {answer.rejected && (
            <details>
              <summary>The model's answer was blocked by the checker</summary>
              <p className="muted">“{answer.rejected}”</p>
              <p className="muted">{answer.problems?.join("; ")}</p>
            </details>
          )}
          {answer.note && <span className="tag">{answer.note}</span>}
        </div>
      )}
    </section>
  );
}
