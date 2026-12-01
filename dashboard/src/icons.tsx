import type { FactStatus, Sensor } from "./types";

// Line icons in one style (24 grid, 1.5 stroke, round caps), drawn after lucide.
function Line({ size = 16, children }: { size?: number; children: React.ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="icon"
    >
      {children}
    </svg>
  );
}

const SENSOR_PATHS: Record<Sensor, React.ReactNode> = {
  camera: (
    <>
      <path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z" />
      <circle cx="12" cy="13" r="3" />
    </>
  ),
  microphone: (
    <>
      <rect x="9" y="2" width="6" height="12" rx="3" />
      <path d="M19 10v1a7 7 0 0 1-14 0v-1M12 18v4" />
    </>
  ),
  phone: (
    <>
      <rect x="6" y="2" width="12" height="20" rx="2.5" />
      <path d="M11 18h2" />
    </>
  ),
};

export function SensorIcon({ sensor, size = 16 }: { sensor: Sensor; size?: number }) {
  return <Line size={size}>{SENSOR_PATHS[sensor]}</Line>;
}

export function SpeakerIcon({ on, size = 16 }: { on: boolean; size?: number }) {
  return (
    <Line size={size}>
      <path d="M11 5 6 9H3v6h3l5 4z" />
      {on ? <path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13" /> : <path d="m16 9 5 6m0-6-5 6" />}
    </Line>
  );
}

export function CheckIcon({ size = 16, draw = false }: { size?: number; draw?: boolean }) {
  return (
    <Line size={size}>
      <path d="m5 12.5 4.5 4.5L19 7.5" className={draw ? "draw" : undefined} pathLength={1} />
    </Line>
  );
}

export function CrossIcon({ size = 16, draw = false }: { size?: number; draw?: boolean }) {
  return (
    <Line size={size}>
      <path d="M6 6l12 12M18 6 6 18" className={draw ? "draw" : undefined} pathLength={1} />
    </Line>
  );
}

export function ArrowIcon({ size = 16 }: { size?: number }) {
  return (
    <Line size={size}>
      <path d="M5 12h14M13 6l6 6-6 6" />
    </Line>
  );
}

export function PlayIcon({ playing, size = 16 }: { playing: boolean; size?: number }) {
  return <Line size={size}>{playing ? <path d="M9 5v14M15 5v14" /> : <path d="M7 5v14l12-7z" />}</Line>;
}

/**
 * Pramana's signature: one mark per way of knowing, used wherever a status appears.
 * Observed is a solid dot, inferred a dashed ring, remembered a dot fading to one side,
 * unknown an empty ring.
 */
export function StatusMark({ status, size = 12 }: { status: FactStatus; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 12 12" aria-hidden="true" className={`mark ${status}`}>
      {status === "observed" && <circle cx="6" cy="6" r="5" fill="currentColor" />}
      {status === "inferred" && (
        <>
          <circle cx="6" cy="6" r="4.6" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2.2 1.7" />
          <circle cx="6" cy="6" r="1.6" fill="currentColor" />
        </>
      )}
      {status === "remembered" && (
        <>
          <circle cx="6" cy="6" r="4.6" fill="none" stroke="currentColor" strokeWidth="1.2" opacity="0.55" />
          <path d="M6 1.4a4.6 4.6 0 0 0 0 9.2z" fill="currentColor" />
        </>
      )}
      {status === "unknown" && <circle cx="6" cy="6" r="4.6" fill="none" stroke="currentColor" strokeWidth="1.2" />}
    </svg>
  );
}

/** The wordmark's glyph: a direct observation inside an inference. */
export function LogoMark({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" aria-hidden="true" className="logo-mark">
      <circle cx="10" cy="10" r="8.25" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="3.2 2.3" />
      <circle cx="10" cy="10" r="3.75" fill="currentColor" />
    </svg>
  );
}
