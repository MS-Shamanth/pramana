import { HEALTH_LABEL, fixed, reasonText, valueLabel } from "../labels";
import type { Audio, Health, Motion, PhoneInfo, Revalidation, Vision } from "../types";

const SOUND_GROUPS = ["speech", "typing", "clicking", "footsteps", "door", "knock", "phone_ring", "music", "noise", "silence"];

export function CameraView({ health, vision }: { health: Health; vision: Vision | null }) {
  return (
    <section className="panel camera">
      <div className="camera-frame">
        <img src="/video.mjpg" alt="What the camera sees, with detected people" />
        <div className={`camera-badge ${health.status}`}>
          Camera {HEALTH_LABEL[health.status].toLowerCase()}
          {health.reasons.length ? `: ${reasonText(health.reasons)}` : ""}
        </div>
        {vision && (
          <div className="camera-info">
            {vision.n} {vision.n === 1 ? "person" : "people"} · {fixed(vision.latency_ms ?? null, 0)} ms
          </div>
        )}
      </div>
    </section>
  );
}

export function SoundPanel({ audio }: { audio: Audio | null }) {
  return (
    <section className="panel">
      <h2>Sound <span className="sub">AST · AudioSet</span></h2>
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
        <p className="muted">No sound windows yet.</p>
      )}
    </section>
  );
}

export function MotionPanel({ motion, connected }: { motion: Motion | null; connected?: boolean }) {
  return (
    <section className="panel">
      <h2>Motion <span className="sub">phone in your pocket</span></h2>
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
