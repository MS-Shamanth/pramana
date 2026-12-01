import type { ReplayControls } from "../replay";

function clock(s: number): string {
  const m = Math.floor(s / 60);
  return `${m}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
}

/** Play, pause and seek a replay, and show which step of the script is running. */
export function ReplayBar({ controls }: { controls: ReplayControls }) {
  const { file, index, playing, speed, step, stepNumber } = controls;
  const frames = file.frames;
  const t = frames[index]?.t ?? 0;
  const end = frames[frames.length - 1]?.t ?? file.meta.duration;
  return (
    <section className="panel replay-bar" aria-label="Replay controls">
      <div className="replay-row">
        <button type="button" className="primary" onClick={() => controls.play(!playing)} aria-label={playing ? "Pause" : "Play"}>
          {playing ? "❚❚ Pause" : "▶ Play"}
        </button>
        <span className="replay-time">
          {clock(t)} / {clock(end)}
        </span>
        <input
          type="range"
          min={0}
          max={frames.length - 1}
          value={index}
          onChange={(e) => controls.seek(Number(e.target.value))}
          aria-label="Position in the replay"
        />
        <div className="speeds" role="group" aria-label="Speed">
          {[1, 2, 4].map((s) => (
            <button key={s} type="button" className={s === speed ? "toggle on" : "toggle"} onClick={() => controls.setSpeed(s)}>
              {s}×
            </button>
          ))}
        </div>
      </div>
      <div className="replay-steps" aria-hidden="true">
        {file.steps.map((s, i) => {
          const next = file.steps[i + 1]?.t ?? end;
          return (
            <button
              key={s.id}
              type="button"
              className={i + 1 === stepNumber ? "replay-step on" : "replay-step"}
              style={{ flexGrow: Math.max(next - s.t, 1) }}
              title={s.text}
              onClick={() => controls.seek(Math.round(s.t / file.meta.dt))}
            >
              {i + 1}
            </button>
          );
        })}
      </div>
      {step && (
        <p className="replay-text">
          <b>
            Step {stepNumber} of {file.steps.length}:
          </b>{" "}
          {step.text}
        </p>
      )}
      <p className="hint">
        Replay of the {file.meta.name}. {file.meta.note}
      </p>
    </section>
  );
}
