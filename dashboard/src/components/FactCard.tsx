import { SensorIcon, StatusIcon } from "../icons";
import { SENSOR_LABEL, STATUS_HELP, STATUS_LABEL, seconds, valueLabel } from "../labels";
import type { Fact } from "../types";

function ProbabilityBar({ fact }: { fact: Fact }) {
  const [lo, hi] = fact.interval;
  return (
    <div className="prob" title={`Probability ${Math.round(fact.probability * 100)}%, interval ${Math.round(lo * 100)}–${Math.round(hi * 100)}%`}>
      <div className="prob-track">
        <div className="prob-band" style={{ left: `${lo * 100}%`, width: `${Math.max(0, hi - lo) * 100}%` }} />
        <div className="prob-mark" style={{ left: `${fact.probability * 100}%` }} />
        <div className="prob-half" />
      </div>
      <span className="prob-text">{Math.round(fact.probability * 100)}%</span>
    </div>
  );
}

export function FactCard({ fact, now }: { fact: Fact; now: number }) {
  const unknown = fact.status === "unknown";
  return (
    <article className={`fact ${fact.status}`}>
      <header className="fact-head">
        <span className="fact-title">{fact.title}</span>
        <span className={`status-pill ${fact.status}`} title={STATUS_HELP[fact.status]}>
          <StatusIcon status={fact.status} />
          {STATUS_LABEL[fact.status]}
        </span>
      </header>
      <div className="fact-value">
        {unknown ? (
          <>
            <span className="unknown-value">Unknown</span>
            <span className="leaning">leaning {valueLabel(fact.key, fact.value).toLowerCase()}</span>
          </>
        ) : (
          valueLabel(fact.key, fact.value)
        )}
      </div>
      <ProbabilityBar fact={fact} />
      <p className="statement">{fact.statement}</p>
      <div className="chips">
        {fact.evidence.map((e) => {
          const against = e.supports === false;
          return (
            <span
              key={e.sensor}
              className={against ? "chip evidence against" : "chip evidence"}
              title={`${SENSOR_LABEL[e.sensor]}${against ? " points the other way" : " supports this"} · strength ${e.strength} · counts ${Math.round(e.weight * 100)}% per step`}
            >
              <SensorIcon sensor={e.sensor} size={13} />
              {e.text}
              <i className="strength" aria-hidden="true">
                <b style={{ width: `${Math.min(1, e.strength / 3) * 100}%` }} />
              </i>
            </span>
          );
        })}
        {fact.unavailable.map((s) => (
          <span key={s} className="chip missing" title={`${SENSOR_LABEL[s]} has failed, so it cannot inform this fact`}>
            <SensorIcon sensor={s} size={13} />
            {SENSOR_LABEL[s].toLowerCase()} failed
          </span>
        ))}
      </div>
      <footer className="fact-foot">
        {fact.last_observed !== null && fact.status !== "observed"
          ? `last observed ${seconds(now - fact.last_observed)} ago`
          : `${STATUS_LABEL[fact.status].toLowerCase()} for ${seconds(now - fact.since)}`}
      </footer>
    </article>
  );
}
