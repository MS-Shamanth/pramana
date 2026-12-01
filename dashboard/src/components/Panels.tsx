import { HEALTH_LABEL, fixed, reasonText, valueLabel } from "../labels";
import type { Audio, Health, Motion, PhoneInfo, Revalidation, Vision } from "../types";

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
      <rect width={W} height={H} fill={failed ? "#000" : "#0b1224"} />
      {!failed && <text x={14} y={26} className="pose-note">pose keypoints only: no camera images in a replay</text>}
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
            <rect x={x1 * W} y={y1 * H} width={(x2 - x1) * W} height={(y2 - y1) * H} className="pose-box" />
            <text x={x1 * W + 6} y={y1 * H + 18} className="pose-label">person {p.id ?? i + 1}</text>
            {head && <circle cx={head.x} cy={head.y} r={head.r} className="pose-head" />}
            {BONES.map(([a, b]) => {
              const pa = at(a);
              const pb = at(b);
              return pa && pb ? <line key={`${a}-${b}`} x1={pa[0]} y1={pa[1]} x2={pb[0]} y2={pb[1]} className="pose-bone" /> : null;
            })}
            {kp.map((_, j) => {
              const pt = at(j);
              return pt ? <circle key={j} cx={pt[0]} cy={pt[1]} r={j < 5 ? 4 : 5} className="pose-joint" /> : null;
            })}
          </g>
        );
      })}
    </svg>
  );
}

export function CameraView({ health, vision, replay = false }: { health: Health; vision: Vision | null; replay?: boolean }) {
  return (
    <section className="panel camera">
      <div className="camera-frame">
        {replay ? (
          <PoseView vision={vision} failed={health.status === "FAILED"} />
        ) : (
          <img src="/video.mjpg" alt="What the camera sees, with detected people" />
        )}
        <div className={`camera-badge ${health.status}`}>
          Camera {HEALTH_LABEL[health.status].toLowerCase()}
          {health.reasons.length ? `: ${reasonText(health.reasons)}` : ""}
        </div>
        {vision && (
          <div className="camera-info">
            {vision.n} {vision.n === 1 ? "person" : "people"}
            {vision.latency_ms !== null && vision.latency_ms !== undefined && ` · ${fixed(vision.latency_ms, 0)} ms`}
          </div>
        )}
      </div>
    </section>
  );
}

/** Shown over a panel whose sensor has failed: its readings are not used as evidence. */
function NotUsed({ health, what }: { health?: Health; what: string }) {
  if (health?.status !== "FAILED") return null;
  return (
    <p className="not-used">
      Not used as evidence: the {what} has failed{health.reasons.length ? ` (${reasonText(health.reasons)})` : ""}.
    </p>
  );
}

export function SoundPanel({ audio, health }: { audio: Audio | null; health?: Health }) {
  const failed = health?.status === "FAILED";
  return (
    <section className={failed ? "panel failed-panel" : "panel"}>
      <h2>Sound <span className="sub">AST · AudioSet</span></h2>
      <NotUsed health={health} what="microphone" />
      {audio ? (
        <>
          <div className="bars">
            {SOUND_GROUPS.map((g) => {
              const p = audio.groups[g] ?? 0;
              return (
                <div key={g} className="bar-row">
                  <span>{g.replace("_", " ")}</span>
                  <div className="bar">
                    <i style={{ width: `${Math.round(p * 100)}%` }} />
                  </div>
                  <b>{fixed(p)}</b>
                </div>
              );
            })}
          </div>
          <div className="top-sounds">{audio.top.slice(0, 3).map(([label, p]) => `${label} ${fixed(p)}`).join(" · ")}</div>
        </>
      ) : (
        !failed && <p className="muted">Waiting for the first 2 s of sound…</p>
      )}
    </section>
  );
}

export function MotionPanel({ motion, connected, health }: { motion: Motion | null; connected?: boolean; health?: Health }) {
  const failed = health?.status === "FAILED";
  return (
    <section className={failed ? "panel failed-panel" : "panel"}>
      <h2>Motion <span className="sub">phone in your pocket</span></h2>
      {connected !== false && <NotUsed health={health} what="phone" />}
      {motion ? (
        <div className="kv">
          <span>movement</span>
          <b>{valueLabel("movement", motion.movement)}</b>
          <span>carried</span>
          <b>{motion.carried === null ? "deciding…" : motion.carried ? "yes" : "no (on a table?)"}</b>
          <span>step rhythm</span>
          <b>{motion.step_hz ? `${fixed(motion.step_hz)} Hz` : "–"}</b>
          <span>energy</span>
          <b>{fixed(motion.lin_rms)} m/s²</b>
          <span>rotation</span>
          <b>{fixed(motion.rot_rms, 0)} °/s</b>
        </div>
      ) : (
        <p className="muted">
          {connected === false
            ? "The phone is not connected. Scan the QR code in the Phone panel with Chrome on the phone, tap Start, then put it in your pocket."
            : failed
              ? ""
              : "Waiting for the first 2 s of motion…"}
        </p>
      )}
    </section>
  );
}

export function PhonePanel({ phone }: { phone: PhoneInfo | null }) {
  if (!phone) return null;
  return (
    <section className="panel phone">
      <h2>Phone</h2>
      <div className="phone-row">
        {phone.url && <img src="/phone-qr.svg" alt="QR code for the phone page" className="qr" />}
        <div className="kv">
          <span>connected</span>
          <b className={phone.connected ? "good" : "bad"}>{phone.connected ? "yes" : "no"}</b>
          <span>clock sync</span>
          <b>{phone.round_trip_ms === null ? "waiting" : `±${fixed(phone.round_trip_ms / 2, 0)} ms`}</b>
          <span>samples</span>
          <b>{phone.received}</b>
          <span>source</span>
          <b>{phone.device?.diag?.source ?? "–"}</b>
        </div>
      </div>
      {!phone.connected && phone.url && <p className="hint">Scan with Chrome on the phone, tap Start, then put the phone in your pocket.</p>}
    </section>
  );
}

export function Revalidations({ items }: { items: Revalidation[] }) {
  if (!items.length) return null;
  const recent = [...items].reverse().slice(0, 4);
  return (
    <section className="panel revalidations">
      <h2>Checked after recovery</h2>
      <ul>
        {recent.map((r) => (
          <li key={`${r.state}-${r.t}`} className={r.confirmed ? "confirmed" : "contradicted"}>
            <b>{r.confirmed ? "✓ Confirmed" : "✗ Contradicted"}</b> {r.title}: {r.claimed_status} “{valueLabel(r.state, r.claimed)}”,
            then observed “{valueLabel(r.state, r.observed)}” after a {fixed(r.outage_s, 0)} s outage
          </li>
        ))}
      </ul>
    </section>
  );
}
