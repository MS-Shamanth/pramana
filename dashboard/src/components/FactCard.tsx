import { SensorIcon, StatusMark } from "../icons";
import { SENSOR_LABEL, STATUS_HELP, STATUS_LABEL, seconds, valueLabel } from "../labels";
import { useChanged, useTween } from "../motion";
import type { Fact, HistoryPoint } from "../types";
import { FactTrace } from "./FactTrace";

/** Probability with its interval: a hairline track, the interval as a band, a tick for the value. */
function Probability({ fact }: { fact: Fact }) {
  const p = useTween(fact.probability);
  const lo = useTween(fact.interval[0]);
  const hi = useTween(fact.interval[1]);
  return (
    <div className="prob" title={`Probability ${Math.round(fact.probability * 100)}%, interval ${Math.round(fact.interval[0] * 100)} to ${Math.round(fact.interval[1] * 100)}%`}>
      <span className="prob-figure">
        {Math.round(p * 100)}
        <small>%</small>
      </span>
      <span className="prob-track">
        <i className="prob-band" style={{ transform: `translateX(${lo * 100}%) scaleX(${Math.max(0.004, hi - lo)})` }} />
        <i className="prob-tick" style={{ transform: `translateX(${p * 100}%)` }} />
      </span>
    </div>
  );
}

/** One fact as a row of the ledger: how it is known, what it is, why, and how sure. */
export function FactCard({
  fact,
  now,
  history,
  open,
  onToggle,
}: {
  fact: Fact;
  now: number;
  history: HistoryPoint[];
  open: boolean;
  onToggle: () => void;
}) {
  const changed = useChanged(`${fact.status}|${fact.value}`);
  const unknown = fact.status === "unknown";
  const age =
    fact.last_observed !== null && fact.status !== "observed"
      ? `last observed ${seconds(now - fact.last_observed)} ago`
      : `${STATUS_LABEL[fact.status].toLowerCase()} for ${seconds(now - fact.since)}`;
  return (
    <article
      className={`fact ${fact.status}${changed ? " changed" : ""}${open ? " open" : ""}`}
      role="button"
      tabIndex={0}
      aria-expanded={open}
      title={open ? undefined : "Show how Pramana came to know this"}
      onClick={onToggle}
      onKeyDown={(e) => {
        if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          onToggle();
        }
      }}
    >
      <div className="fact-what">
        <span className="fact-title">{fact.title}</span>
        <span className="fact-value" key={`${fact.value}-${unknown}`}>
          {unknown ? "Cannot tell" : valueLabel(fact.key, fact.value)}
        </span>
        <span className={`fact-status ${fact.status}`} title={STATUS_HELP[fact.status]}>
          <StatusMark status={fact.status} key={fact.status} />
          {STATUS_LABEL[fact.status]}
          {unknown && <span className="leaning">, leaning {valueLabel(fact.key, fact.value).toLowerCase()}</span>}
        </span>
      </div>
      <div className="fact-why">
        <p className="statement">{fact.statement}</p>
        <div className="evidence">
          {fact.evidence.map((e) => {
            const against = e.supports === false;
            return (
              <span
                key={e.sensor}
                className={against ? "ev against" : "ev"}
                title={`${SENSOR_LABEL[e.sensor]}${against ? " points the other way" : " supports this"}, strength ${e.strength}, counts ${Math.round(e.weight * 100)}% per step`}
              >
                <SensorIcon sensor={e.sensor} size={14} />
                {e.text}
                <i className="ev-strength" aria-hidden="true">
                  <b style={{ transform: `scaleX(${Math.min(1, e.strength / 3)})` }} />
                </i>
              </span>
            );
          })}
          {fact.unavailable.map((s) => (
            <span key={s} className="ev missing" title={`${SENSOR_LABEL[s]} has failed, so it cannot inform this fact`}>
              <SensorIcon sensor={s} size={14} />
              {SENSOR_LABEL[s].toLowerCase()} failed
            </span>
          ))}
        </div>
      </div>
      <div className="fact-how">
        <Probability fact={fact} />
        <span className="fact-age">{age}</span>
      </div>
      {open && <FactTrace fact={fact} history={history} now={now} />}
    </article>
  );
}
