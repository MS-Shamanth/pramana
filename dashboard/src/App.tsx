import { useEffect, useRef, useState } from "react";
import { Ask } from "./components/Ask";
import { FactCard } from "./components/FactCard";
import { CameraView, MotionPanel, PhonePanel, Revalidations, SoundPanel } from "./components/Panels";
import { ReplayBar } from "./components/ReplayBar";
import { Results } from "./components/Results";
import { SensorPanel } from "./components/Sensors";
import { Timeline } from "./components/Timeline";
import { ArrowIcon, LogoMark, SpeakerIcon, StatusMark } from "./icons";
import { STATUS_HELP, STATUS_LABEL, seconds } from "./labels";
import { post, useLive } from "./live";
import { replayName, useReplay } from "./replay";
import { speechAvailable, useCaption, useSpeakSetting, useSpokenUpdates } from "./speech";
import type { FactStatus, HistoryPoint, Snapshot } from "./types";

const STATUSES: FactStatus[] = ["observed", "inferred", "remembered", "unknown"];
// The ways of knowing in Indian philosophy that Pramana is named after.
const SANSKRIT: Record<FactStatus, string> = {
  observed: "pratyaksha, direct perception",
  inferred: "anumana, inference",
  remembered: "smriti, memory",
  unknown: "no valid source of knowledge",
};

function clock(s: number): string {
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
}

function Brand() {
  return (
    <div className="brand">
      <LogoMark />
      <span className="wordmark">Pramana</span>
    </div>
  );
}

function Legend() {
  return (
    <div className="legend" aria-label="How a fact is known">
      {STATUSES.map((s) => (
        <span key={s} className={`legend-item ${s}`} title={`${STATUS_HELP[s]} (${SANSKRIT[s]})`}>
          <StatusMark status={s} />
          {STATUS_LABEL[s]}
        </span>
      ))}
    </div>
  );
}

function SpeakToggle({ speak, setSpeak }: { speak: boolean; setSpeak: (on: boolean) => void }) {
  if (!speechAvailable) return null;
  return (
    <button
      type="button"
      className={speak ? "ghost on" : "ghost"}
      aria-pressed={speak}
      title="Read out sensor failures, recoveries and how the facts changed, in the browser's own voice"
      onClick={() => setSpeak(!speak)}
    >
      <SpeakerIcon on={speak} /> {speak ? "Speaking" : "Speak"}
    </button>
  );
}

function RecordControls({ snapshot }: { snapshot: Snapshot | null }) {
  const [name, setName] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const recording = snapshot?.recording;
  const toggle = async () => {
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
    <div className="record">
      {recording ? (
        <div className="rec">
          <span className="rec-dot" />
          Recording <span className="mono">{clock(recording.elapsed_s)}</span>
        </div>
      ) : (
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Session name" aria-label="Session name" />
      )}
      <button type="button" className={recording ? "secondary" : "primary"} onClick={toggle} disabled={!snapshot}>
        {recording ? "Stop" : "Record"}
      </button>
      {message && <p className="hint">{message}</p>}
    </div>
  );
}

function Caption() {
  const text = useCaption();
  if (!text) return null;
  return (
    <div className="caption" role="status" aria-live="polite" key={text}>
      <SpeakerIcon on size={16} />
      <span>{text}</span>
    </div>
  );
}

/** The guided-recording step running now (live), so the dashboard shows what is being done. */
function StepBanner({ snapshot }: { snapshot: Snapshot }) {
  const step = snapshot.step;
  if (!step) return null;
  const left = Math.max(0, Math.ceil(step.t + step.seconds - snapshot.t));
  const done = Math.min(1, Math.max(0, (snapshot.t - step.t) / step.seconds));
  return (
    <section className="script" aria-live="polite">
      <div className="script-text" key={step.id}>
        <span className="mono muted">
          Step {step.number} of {step.of} · {left} s left
        </span>
        <p>{step.text}</p>
      </div>
      <div className="script-progress">
        <i style={{ transform: `scaleX(${done})` }} />
      </div>
    </section>
  );
}

/** The page body, the same for a live run and a replay. */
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
  const counts = STATUSES.map((s) => [s, facts.filter((f) => f.status === s).length] as const).filter(([, n]) => n);
  return (
    <div className="content">
      <div className="col-main">
        {above}
        <section className="card ledger rise" style={{ "--i": 0 } as React.CSSProperties}>
          <header className="block-head">
            <h2>What Pramana knows</h2>
            <span className="muted">
              {counts.map(([s, n], i) => (
                <span key={s}>
                  {i > 0 && " · "}
                  {n} {STATUS_LABEL[s].toLowerCase()}
                </span>
              ))}
            </span>
          </header>
          <div className="facts">
            {facts.map((f) => (
              <FactCard key={f.key} fact={f} now={snapshot.t} />
            ))}
          </div>
        </section>
        <section className="card rise" style={{ "--i": 1 } as React.CSSProperties}>
          <header className="block-head">
            <h2>Last two minutes</h2>
            <span className="muted">sensor health, then how each fact was known</span>
          </header>
          <Timeline history={history} facts={facts} now={snapshot.t} />
        </section>
        <section className="card pair rise" style={{ "--i": 2 } as React.CSSProperties}>
          <SoundPanel audio={snapshot.audio} health={snapshot.health.microphone} />
          <MotionPanel motion={snapshot.motion} connected={replay ? undefined : snapshot.phone?.connected} health={snapshot.health.phone} />
        </section>
        {!replay && <Results />}
      </div>
      <div className="col-side">
        <div className="rise" style={{ "--i": 1 } as React.CSSProperties}>
          <CameraView health={snapshot.health.camera} vision={snapshot.vision} replay={replay} />
        </div>
        <Revalidations items={snapshot.scene?.revalidations ?? []} />
        <div className="rise" style={{ "--i": 2 } as React.CSSProperties}>
          <Ask assistant={snapshot.assistant} voice={snapshot.voice} speak={speak} offline={replay ? () => latest.current : undefined} />
        </div>
      </div>
    </div>
  );
}

function Sidebar({ snapshot, replay }: { snapshot: Snapshot | null; replay: boolean }) {
  return (
    <aside className="sidebar">
      <Brand />
      <p className="tagline">AI that knows how it knows</p>
      <nav className="side-section" aria-label="Sensors">
        <h3>Sensors</h3>
        {snapshot ? <SensorPanel snapshot={snapshot} readOnly={replay} /> : <p className="muted">Connecting</p>}
      </nav>
      {!replay && snapshot?.phone && (
        <section className="side-section">
          <h3>Phone</h3>
          <PhonePanel phone={snapshot.phone} />
        </section>
      )}
      <div className="side-foot">
        {replay ? (
          <a className="link" href="https://github.com/MS-Shamanth/pramana">
            Source on GitHub <ArrowIcon size={14} />
          </a>
        ) : (
          <>
            <RecordControls snapshot={snapshot} />
            <a className="link" href="/guide">
              Guided recording <ArrowIcon size={14} />
            </a>
            <a className="link" href="/?replay=demo">
              Demo replay <ArrowIcon size={14} />
            </a>
          </>
        )}
      </div>
    </aside>
  );
}

function LiveApp() {
  const { snapshot, connected, history } = useLive();
  const [speak, setSpeak] = useSpeakSetting();
  useSpokenUpdates(snapshot, speak);
  const models = snapshot?.scene?.models === "learned" ? "trained evidence models" : "rule-based evidence models";
  return (
    <div className="shell">
      <Sidebar snapshot={snapshot} replay={false} />
      <main className="main">
        <header className="page-head">
          <div className="page-title">
            <h1>The desk, live</h1>
            <span className="mono muted">
              {snapshot ? `${clock(snapshot.t)} · ${models}` : "connecting"}
            </span>
          </div>
          <Legend />
          <div className="page-actions">
            <SpeakToggle speak={speak} setSpeak={setSpeak} />
            <span className={connected ? "conn on" : "conn"} title={connected ? "Receiving the live state" : "Not connected to Pramana"}>
              <span className={`dot ${connected ? "OK live" : "FAILED"}`} />
              {connected ? "Live" : "Offline"}
            </span>
          </div>
        </header>
        {snapshot ? (
          <Dashboard snapshot={snapshot} history={history} speak={speak} replay={false} above={<StepBanner snapshot={snapshot} />} />
        ) : (
          <div className="splash">{connected ? "Waiting for the first readings" : "Connecting to Pramana on this laptop"}</div>
        )}
      </main>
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
    <div className="shell">
      <Sidebar snapshot={snapshot} replay />
      <main className="main">
        <header className="page-head">
          <div className="page-title">
            <h1>Demo replay</h1>
            <span className="mono muted" title="Space: play or pause · ← →: 5 s back or forward">
              {controls ? `${controls.file.meta.synthetic ? "synthetic inputs" : "recorded session"} · ${seconds(controls.file.meta.duration)}` : "loading"}
            </span>
          </div>
          <Legend />
          <div className="page-actions">
            <SpeakToggle speak={speak} setSpeak={setSpeak} />
          </div>
        </header>
        {snapshot && controls ? (
          <Dashboard snapshot={snapshot} history={history} speak={speak} replay above={<ReplayBar controls={controls} />} />
        ) : (
          <div className="splash">{error ?? "Loading the replay"}</div>
        )}
      </main>
      <Caption />
    </div>
  );
}

export default function App() {
  const replay = replayName();
  return replay ? <ReplayApp name={replay} /> : <LiveApp />;
}
