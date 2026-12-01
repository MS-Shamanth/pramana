import { useState } from "react";
import { Ask } from "./components/Ask";
import { FactCard } from "./components/FactCard";
import { CameraView, MotionPanel, PhonePanel, Revalidations, SoundPanel } from "./components/Panels";
import { Results } from "./components/Results";
import { SensorPanel } from "./components/Sensors";
import { Timeline } from "./components/Timeline";
import { SpeakerIcon } from "./icons";
import { seconds } from "./labels";
import { post, useLive } from "./live";
import { speechAvailable, useCaption, useSpeakSetting, useSpokenUpdates } from "./speech";
import type { Snapshot } from "./types";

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
      <div className="brand">
        <span className="logo" aria-hidden="true" />
        <div>
          <h1>Pramana</h1>
          <p>AI that knows how it knows</p>
        </div>
      </div>
      <div className="legend" aria-label="Status legend">
        <span className="legend-item observed">observed</span>
        <span className="legend-item inferred">inferred</span>
        <span className="legend-item remembered">remembered</span>
        <span className="legend-item unknown">unknown</span>
      </div>
      <div className="actions">
        {snapshot?.scene?.models && (
          <span className="tag" title="Evidence models: rule-based starting values, or trained on guided recordings">
            {snapshot.scene.models === "learned" ? "trained evidence models" : "rule-based evidence models"}
          </span>
        )}
        {message && <span className="tag">{message}</span>}
        {speechAvailable && (
          <button
            type="button"
            className={speak ? "toggle on" : "toggle"}
            aria-pressed={speak}
            title="Read out sensor failures, recoveries and how the facts changed (the browser's own voice; nothing leaves the laptop)"
            onClick={() => setSpeak(!speak)}
          >
            <SpeakerIcon on={speak} /> {speak ? "Speaking" : "Speak"}
          </button>
        )}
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

export default function App() {
  const { snapshot, connected, history } = useLive();
  const [speak, setSpeak] = useSpeakSetting();
  useSpokenUpdates(snapshot, speak);
  if (!snapshot) {
    return (
      <div className="app">
        <TopBar snapshot={null} connected={connected} speak={speak} setSpeak={setSpeak} />
        <div className="splash">{connected ? "Waiting for data…" : "Connecting to Pramana…"}</div>
      </div>
    );
  }
  const facts = snapshot.scene?.facts ?? [];
  return (
    <div className="app">
      <TopBar snapshot={snapshot} connected={connected} speak={speak} setSpeak={setSpeak} />
      <main className="layout">
        <div className="main-col">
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
            <SoundPanel audio={snapshot.audio} />
            <MotionPanel motion={snapshot.motion} connected={snapshot.phone?.connected} />
          </div>
          <Results />
        </div>
        <aside className="side-col">
          <CameraView health={snapshot.health.camera} vision={snapshot.vision} />
          <Ask assistant={snapshot.assistant} voice={snapshot.voice} speak={speak} />
          <SensorPanel snapshot={snapshot} />
          <PhonePanel phone={snapshot.phone} />
        </aside>
      </main>
      <Caption />
    </div>
  );
}
