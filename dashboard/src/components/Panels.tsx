import { CheckIcon, CrossIcon } from "../icons";
import { HEALTH_LABEL, fixed, reasonText, valueLabel } from "../labels";
import type { Audio, Fact, Health, Motion, PhoneInfo, Revalidation, Scoreboard, Vision } from "../types";
import { InferredScene } from "./InferredScene";

const SOUND_GROUPS = ["speech", "typing", "clicking", "footsteps", "door", "knock", "phone_ring", "music", "noise", "silence"];

// COCO keypoint pairs that make up a stick figure.
const BONES: [number, number][] = [
  [0, 1], [0, 2], [1, 3], [2, 4], [5, 6], [5, 7], [7, 9], [6, 8], [8, 10],
  [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
];

/** What YOLO26 found, drawn as boxes and stick figures: the replay carries no camera images. */
function PoseView({ vision, failed }: { vision: Vision | null; failed: boolean }) {
  const persons = failed ? [] : (vision?.persons ?? []);
  const W = 640;
  const H = 480;
  return (
    <svg className="pose-view" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Detected people, drawn from their pose keypoints">
      {!failed && (
        <g className="pose-grid">
          {[1, 2, 3].map((i) => (
            <line key={`v${i}`} x1={(W / 4) * i} x2={(W / 4) * i} y1={0} y2={H} />
          ))}
          {[1, 2].map((i) => (
            <line key={`h${i}`} x1={0} x2={W} y1={(H / 3) * i} y2={(H / 3) * i} />
          ))}
        </g>
      )}
      {persons.map((p, i) => {
        const kp = p.kp ?? [];
        const at = (j: number) => (kp[j] && kp[j][2] > 0.5 ? [kp[j][0] * W, kp[j][1] * H] : null);
        const [x1, y1, x2, y2] = p.box ?? [0, 0, 0, 0];
        const [nose, leftEar, rightEar] = [at(0), at(3), at(4)];
        const head =
          nose && leftEar && rightEar
            ? { x: (leftEar[0] + rightEar[0] + nose[0]) / 3, y: (leftEar[1] + rightEar[1] + nose[1]) / 3, r: Math.abs(leftEar[0] - rightEar[0]) * 0.75 }
            : null;
        return (
          <g key={p.id ?? i}>
            <rect x={x1 * W} y={y1 * H} width={(x2 - x1) * W} height={(y2 - y1) * H} rx={6} className="pose-box" />
            <text x={x1 * W + 10} y={y1 * H + 22} className="pose-label">
              person {p.id ?? i + 1}
            </text>
            {head && <circle cx={head.x} cy={head.y} r={head.r} className="pose-head" />}
            {BONES.map(([a, b]) => {
              const pa = at(a);
              const pb = at(b);
              return pa && pb ? <line key={`${a}-${b}`} x1={pa[0]} y1={pa[1]} x2={pb[0]} y2={pb[1]} className="pose-bone" /> : null;
            })}
            {kp.map((_, j) => {
              const pt = at(j);
              return pt ? <circle key={j} cx={pt[0]} cy={pt[1]} r={j < 5 ? 3 : 4} className="pose-joint" /> : null;
            })}
          </g>
        );
      })}
    </svg>
  );
}

export function CameraView({
  health,
  vision,
  facts = [],
  replay = false,
}: {
  health: Health;
  vision: Vision | null;
  facts?: Fact[];
  replay?: boolean;
}) {
  const failed = health.status === "FAILED";
  return (
    <section className="card camera">
      <div className={`camera-frame ${health.status}`}>
        {replay ? <PoseView vision={vision} failed={failed} /> : <img src="/video.mjpg" alt="What the camera sees, with detected people" />}
        {failed && (
          <>
            <InferredScene facts={facts} />
            <div className="camera-lost">
              <span>Camera failed</span>
              <small>{reasonText(health.reasons)}</small>
            </div>
          </>
        )}
      </div>
      <div className="camera-meta">
        <span className={`dot ${health.status}`} />
        <span>Camera {HEALTH_LABEL[health.status].toLowerCase()}</span>
        {vision && !failed && (
          <span className="mono muted">
            {vision.n} {vision.n === 1 ? "person" : "people"}
            {vision.latency_ms !== null && vision.latency_ms !== undefined && ` · ${fixed(vision.latency_ms, 0)} ms`}
          </span>
        )}
        {replay && <span className="mono muted push">pose only, no images</span>}
      </div>
    </section>
  );
}

/** Shown when a sensor has failed: its readings are not used as evidence. */
function NotUsed({ health, what }: { health?: Health; what: string }) {
  if (health?.status !== "FAILED") return null;
  return (
    <p className="not-used">
      Not used as evidence while the {what} has failed{health.reasons.length ? `, ${reasonText(health.reasons)}` : ""}
    </p>
  );
}

export function SoundPanel({ audio, health }: { audio: Audio | null; health?: Health }) {
  const failed = health?.status === "FAILED";
  const ranked = audio ? [...SOUND_GROUPS].sort((a, b) => (audio.groups[b] ?? 0) - (audio.groups[a] ?? 0)) : [];
  return (
    <section className={failed ? "block failed" : "block"}>
      <header className="block-head">
        <h2>Sound</h2>
        <span className="muted">AST on AudioSet, last 2 s</span>
      </header>
      <NotUsed health={health} what="microphone" />
      {audio ? (
        <>
          <div className="bars">
            {ranked.slice(0, 6).map((g) => {
              const p = audio.groups[g] ?? 0;
              return (
                <div key={g} className="bar-row">
                  <span>{g.replace("_", " ")}</span>
                  <span className="bar">
                    <i style={{ transform: `scaleX(${p})` }} />
                  </span>
                  <b>{fixed(p)}</b>
                </div>
              );
            })}
          </div>
          <p className="hint mono">{audio.top.slice(0, 3).map(([label, p]) => `${label} ${fixed(p)}`).join("  ·  ")}</p>
        </>
      ) : (
        !failed && <p className="muted">Waiting for the first 2 s of sound</p>
      )}
    </section>
  );
}

export function MotionPanel({ motion, connected, health }: { motion: Motion | null; connected?: boolean; health?: Health }) {
  const failed = health?.status === "FAILED";
  return (
    <section className={failed ? "block failed" : "block"}>
      <header className="block-head">
        <h2>Motion</h2>
        <span className="muted">phone in your pocket</span>
      </header>
      {connected !== false && <NotUsed health={health} what="phone" />}
      {motion ? (
        <dl className="kv">
          <dt>Movement</dt>
          <dd>{valueLabel("movement", motion.movement)}</dd>
          <dt>Carried</dt>
          <dd>{motion.carried === null ? "deciding" : motion.carried ? "yes" : "no, on a table"}</dd>
          <dt>Step rhythm</dt>
          <dd className="mono">{motion.step_hz ? `${fixed(motion.step_hz)} Hz` : "–"}</dd>
          <dt>Energy</dt>
          <dd className="mono">{fixed(motion.lin_rms)} m/s²</dd>
          <dt>Rotation</dt>
          <dd className="mono">{fixed(motion.rot_rms, 0)} °/s</dd>
        </dl>
      ) : (
        <p className="muted">
          {connected === false
            ? "The phone is not connected. Scan the code in the sidebar with Chrome on the phone, tap Start, then put it in your pocket"
            : failed
              ? ""
              : "Waiting for the first 2 s of motion"}
        </p>
      )}
    </section>
  );
}

export function PhonePanel({ phone }: { phone: PhoneInfo | null }) {
  if (!phone) return null;
  return (
    <div className="phone">
      {!phone.connected && phone.url && (
        <>
          <img src="/phone-qr.svg" alt="QR code for the phone page" className="qr" />
          <p className="muted">Scan with Chrome on the phone, tap Start, then put it in your pocket</p>
        </>
      )}
      <dl className="kv">
        <dt>Clock sync</dt>
        <dd className="mono">{phone.round_trip_ms === null ? "waiting" : `±${fixed(phone.round_trip_ms / 2, 0)} ms`}</dd>
        <dt>Samples</dt>
        <dd className="mono">{phone.received.toLocaleString("en-IN")}</dd>
      </dl>
    </div>
  );
}

const Q = (s: string) => `\u201c${s}\u201d`;

/** Right, wrong and "cannot tell" as one small bar, with the counts beside it. */
function Tally({ label, right, wrong, unsure, mine }: { label: string; right: number; wrong: number; unsure?: number; mine?: boolean }) {
  const total = right + wrong + (unsure ?? 0);
  const part = (n: number) => `${total ? (n / total) * 100 : 0}%`;
  return (
    <div className={`tally${mine ? " mine" : ""}`}>
      <span className="tally-label">{label}</span>
      <span className="tally-bar" aria-hidden="true">
        <i className="right" style={{ width: part(right) }} />
        <i className="wrong" style={{ width: part(wrong) }} />
        {unsure ? <i className="unsure" style={{ width: part(unsure) }} /> : null}
      </span>
      <span className="tally-count mono">
        {right}/{right + wrong} right{unsure ? ` · ${unsure} cannot tell` : ""}
      </span>
    </div>
  );
}

export function Revalidations({ items, scoreboard }: { items: Revalidation[]; scoreboard?: Scoreboard }) {
  const mine = scoreboard?.pramana;
  const kept = scoreboard?.last_reading;
  const checks = mine ? mine.right + mine.wrong + mine.cannot_tell : 0;
  if (!items.length && !checks) return null;
  const recent = [...items].reverse().slice(0, 4);
  return (
    <section className="card checks">
      <header className="block-head">
        <h2>Checked after recovery</h2>
        <span className="muted">what a returning sensor found</span>
      </header>
      {mine && kept && checks > 0 && (
        <div className="scoreboard" title="Each time a failed sensor came back, what Pramana believed during the outage was compared with what the sensor saw again. The same check is applied to a system that keeps the failed sensor's last reading.">
          <Tally label="Pramana" right={mine.right} wrong={mine.wrong} unsure={mine.cannot_tell} mine />
          <Tally label="Keeping the last reading" right={kept.right} wrong={kept.wrong} />
        </div>
      )}
      <ul>
        {recent.map((r) => (
          <li key={`${r.state}-${r.t}`} className={r.confirmed ? "confirmed" : "contradicted"}>
            <span className="check-icon">{r.confirmed ? <CheckIcon draw /> : <CrossIcon draw />}</span>
            <span>
              <b>{r.title}</b> {r.confirmed ? "confirmed" : "corrected"}
              <span className="muted">
                {" "}
                {r.claimed_status} {Q(valueLabel(r.state, r.claimed))}
                {r.confirmed ? "" : `, observed ${Q(valueLabel(r.state, r.observed))}`}
              </span>
              {r.kept != null && r.kept !== r.claimed && (
                <span className={`kept ${r.kept_right ? "right" : "wrong"}`}>
                  The last reading said {Q(valueLabel(r.state, r.kept))}: {r.kept_right ? "right" : "wrong"}
                </span>
              )}
            </span>
            <span className="mono muted">{fixed(r.outage_s, 0)} s out</span>
          </li>
        ))}
      </ul>
    </section>
  );
}