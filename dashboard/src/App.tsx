import { useEffect, useRef, useState } from "react";
import { Ask } from "./components/Ask";
import { FactCard } from "./components/FactCard";
import { CameraView, MotionPanel, PhonePanel, Revalidations, SoundPanel } from "./components/Panels";
import { ReplayBar } from "./components/ReplayBar";
import { Results } from "./components/Results";
import { SensorPanel } from "./components/Sensors";
import { Timeline } from "./components/Timeline";
import { SpeakerIcon } from "./icons";
import { seconds } from "./labels";
import { post, useLive } from "./live";
import { replayName, useReplay } from "./replay";
import { speechAvailable, useCaption, useSpeakSetting, useSpokenUpdates } from "./speech";
import type { HistoryPoint, Snapshot } from "./types";

function Brand() {
  return (
    <div className="brand">
      <span className="logo" aria-hidden="true" />
      <div>
        <h1>Pramana</h1>
        <p>AI that knows how it knows</p>
      </div>
    </div>
  );
}

function Legend() {
  return (
    <div className="legend" aria-label="Status legend">
      <span className="legend-item observed">observed</span>
      <span className="legend-item inferred">inferred</span>
      <span className="legend-item remembered">remembered</span>
      <span className="legend-item unknown">unknown</span>
    </div>
  );
}

function SpeakToggle({ speak, setSpeak }: { speak: boolean; setSpeak: (on: boolean) => void }) {
  if (!speechAvailable) return null;
  return (
    <button
      type="button"
      className={speak ? "toggle on" : "toggle"}
      aria-pressed={speak}
      title="Read out sensor failures, recoveries and how the facts changed (the browser's own voice; nothing leaves the computer)"
      onClick={() => setSpeak(!speak)}
    >
      <SpeakerIcon on={speak} /> {speak ? "Speaking" : "Speak"}
    </button>
  );
}

function TopBar({
  snapshot,
  connected,
  speak,
  setSpeak,
}: {
  snapshot: Snapshot | null;
  connected: boolean;
  speak: boolean;
  setSpeak: (on: boolean) => void;
}) {
  const [name, setName] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const recording = snapshot?.recording;
  const toggleRecording = async () => {
    try {
      if (recording) {
        const r = (await post("/api/recording", { action: "stop" })) as { dir: string };
        setMessage(`Saved ${r.dir.split(/[\\/]/).pop()}`);
      } else {
        await post("/api/recording", { action: "start", name: name || null });
        setMessage(null);
      }
    } catch (e) {
      setMessage((e as Error).message);
    }
  };
  return (
    <header className="topbar">
      <Brand />
      <Legend />
      <div className="actions">
        {snapshot?.scene?.models && (
          <span className="tag" title="Evidence models: rule-based starting values, or trained on guided recordings">
            {snapshot.scene.models === "learned" ? "trained evidence models" : "rule-based evidence models"}
          </span>
        )}
        {message && <span className="tag">{message}</span>}
        <SpeakToggle speak={speak} setSpeak={setSpeak} />
        {recording ? (
          <span className="rec">● REC {seconds(recording.elapsed_s)}</span>
        ) : (
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="session name" aria-label="Session name" />
        )}
        <button type="button" className={recording ? "danger" : "primary"} onClick={toggleRecording} disabled={!snapshot}>
          {recording ? "Stop recording" : "Record"}
        </button>
        <a className="button ghost" href="/guide">
          Guided recording
        </a>
        <a className="button ghost" href="/?replay=demo" title="The demo script as a replay with synthetic inputs (no sensors used)">
          Demo replay
        </a>
        <span className={connected ? "conn on" : "conn"}>{connected ? "live" : "offline"}</span>
      </div>
    </header>
  );
}

function Caption() {
  const text = useCaption();
  if (!text) return null;
  return (
    <div className="caption" role="status" aria-live="polite">
      <SpeakerIcon on /> {text}
    </div>
  );
}

/** The guided-recording step running now (live), so the dashboard shows what is being done. */
function StepBanner({ snapshot }: { snapshot: Snapshot }) {
  const step = snapshot.step;
  if (!step) return null;
  const left = Math.max(0, Math.ceil(step.t + step.seconds - snapshot.t));
  return (
    <section className="panel replay-bar step-banner" aria-live="polite">
      <p className="replay-text">
        <b>
          Step {step.number} of {step.of}:
        </b>{" "}
        {step.text} <span className="step-left">{left} s</span>
      </p>
    </section>
  );
}

/** The dashboard body, the same for a live run and a replay. */
function Dashboard({
  snapshot,
  history,
  speak,
  replay,
  above,
}: {
  snapshot: Snapshot;
  history: HistoryPoint[];
  speak: boolean;
  replay: boolean;
  above?: React.ReactNode;
}) {
  const facts = snapshot.scene?.facts ?? [];
  const latest = useRef(snapshot);
  latest.current = snapshot;
  return (
    <main className="layout">
      <div className="main-col">
        {above}
        <section className="panel scene">
          <h2>
            What Pramana knows <span className="sub">every fact says how it is known</span>
          </h2>
          <div className="facts">
            {facts.map((f) => (
              <FactCard key={f.key} fact={f} now={snapshot.t} />
            ))}
          </div>
        </section>
        <Revalidations items={snapshot.scene?.revalidations ?? []} />
        <section className="panel">
          <h2>
            Last two minutes <span className="sub">sensor health and how each fact was known</span>
          </h2>
          <Timeline history={history} facts={facts} now={snapshot.t} />
        </section>
        <div className="two">
          <SoundPanel audio={snapshot.audio} health={snapshot.health.microphone} />
          <MotionPanel motion={snapshot.motion} connected={replay ? undefined : snapshot.phone?.connected} health={snapshot.health.phone} />
        </div>
        {!replay && <Results />}
      </div>
      <aside className="side-col">
        <CameraView health={snapshot.health.camera} vision={snapshot.vision} replay={replay} />
        <SensorPanel snapshot={snapshot} readOnly={replay} />
        <Ask
          assistant={snapshot.assistant}
          voice={snapshot.voice}
          speak={speak}
          offline={replay ? () => latest.current : undefined}
        />
        {!replay && <PhonePanel phone={snapshot.phone} />}
      </aside>
    </main>
  );
}

function LiveApp() {
  const { snapshot, connected, history } = useLive();
  const [speak, setSpeak] = useSpeakSetting();
  useSpokenUpdates(snapshot, speak);
  return (
    <div className="app">
      <TopBar snapshot={snapshot} connected={connected} speak={speak} setSpeak={setSpeak} />
      {snapshot ? (
        <Dashboard snapshot={snapshot} history={history} speak={speak} replay={false} above={<StepBanner snapshot={snapshot} />} />
      ) : (
        <div className="splash">{connected ? "Waiting for data…" : "Connecting to Pramana…"}</div>
      )}
      <Caption />
    </div>
  );
}

function ReplayApp({ name }: { name: string }) {
  const { snapshot, history, controls, error } = useReplay(name);
  const [speak, setSpeak] = useSpeakSetting();
  useSpokenUpdates(snapshot, speak);
  const keys = useRef(controls);
  keys.current = controls;
  useEffect(() => {
    // Space plays or pauses; the arrow keys jump 5 s (not while typing a question)
    const onKey = (e: KeyboardEvent) => {
      const c = keys.current;
      if (!c || (e.target as HTMLElement).closest("input, textarea, button")) return;
      const step = Math.round(5 / c.file.meta.dt);
      if (e.key === " ") c.play(!c.playing);
      else if (e.key === "ArrowRight") c.seek(c.index + step);
      else if (e.key === "ArrowLeft") c.seek(c.index - step);
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return (
    <div className="app">
      <header className="topbar">
        <Brand />
        <Legend />
        <div className="actions">
          <span className="tag" title="Space: play or pause · ← →: 5 s back or forward">
            replay · {controls?.file.meta.synthetic ? "synthetic inputs" : "recorded session"}
          </span>
          <SpeakToggle speak={speak} setSpeak={setSpeak} />
          <a className="button ghost" href="https://github.com/MS-Shamanth/pramana">
            Source on GitHub
          </a>
        </div>
      </header>
      {snapshot && controls ? (
        <Dashboard snapshot={snapshot} history={history} speak={speak} replay above={<ReplayBar controls={controls} />} />
      ) : (
        <div className="splash">{error ?? "Loading the replay…"}</div>
      )}
      <Caption />
    </div>
  );
}

export default function App() {
  const replay = replayName();
  return replay ? <ReplayApp name={replay} /> : <LiveApp />;
}
