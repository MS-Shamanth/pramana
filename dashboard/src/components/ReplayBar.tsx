import { PlayIcon } from "../icons";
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
    <section className="script" aria-label="Replay controls">
      <div className="script-text" key={stepNumber}>
        {step && (
          <>
            <span className="mono muted">
              Step {stepNumber} of {file.steps.length}
            </span>
            <p>{step.text}</p>
          </>
        )}
      </div>
      <div className="player">
        <button type="button" className="icon-button" onClick={() => controls.play(!playing)} aria-label={playing ? "Pause" : "Play"}>
          <PlayIcon playing={playing} />
        </button>
        <div className="scrub">
          <div className="scrub-steps" aria-hidden="true">
            {file.steps.map((s, i) => {
              const next = file.steps[i + 1]?.t ?? end;
              return (
                <span
                  key={s.id}
                  className={i + 1 === stepNumber ? "seg on" : i + 1 < stepNumber ? "seg done" : "seg"}
                  style={{ flexGrow: Math.max(next - s.t, 1) }}
                />
              );
            })}
          </div>
          <span className="playhead" aria-hidden="true" style={{ transform: `translateX(${(index / Math.max(1, frames.length - 1)) * 100}%)` }} />
          <input
            type="range"
            min={0}
            max={frames.length - 1}
            value={index}
            onChange={(e) => controls.seek(Number(e.target.value))}
            aria-label="Position in the replay"
          />
        </div>
        <span className="mono muted time">
          {clock(t)} / {clock(end)}
        </span>
        <div className="segmented" role="group" aria-label="Speed">
          {[1, 2, 4].map((s) => (
            <button key={s} type="button" className={s === speed ? "on" : ""} onClick={() => controls.setSpeed(s)} aria-pressed={s === speed}>
              {s}×
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
