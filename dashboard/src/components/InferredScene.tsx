import { STATUS_LABEL, valueLabel } from "../labels";
import type { Fact } from "../types";

/**
 * R3, a temporary representation of missing information: while the camera has failed, the
 * camera panel draws what Pramana believes the camera would show, from the other sensors.
 * It is a sketch, never a picture. Its line style is the fact's way of knowing (dashed for
 * inferred, dotted for remembered), the same as the rule beside each fact in the ledger, and
 * its strength follows the probability. Nothing is drawn for a fact that is unknown.
 */

const W = 640;
// a 640-wide camera frame, cropped to the band between the wall and just below the desk edge
const TOP = 110;
const BOTTOM = 430;
const DESK = 404;
const DASH: Record<string, string> = { observed: "none", inferred: "10 8", remembered: "2 7", unknown: "none" };

function strokeFor(f: Fact | undefined) {
  if (!f || f.status === "unknown") return null;
  return {
    className: `sketch-${f.status}`,
    strokeDasharray: DASH[f.status],
    opacity: 0.35 + 0.65 * Math.max(0, (f.probability - 0.5) / 0.5),
  };
}

function SeatedPerson({ x, typing, style }: { x: number; typing: boolean; style: NonNullable<ReturnType<typeof strokeFor>> }) {
  // head and shoulders of someone sitting at the desk, seen from the laptop's camera; the desk
  // edge hides the rest. Typing: forearms forward with both hands on the keyboard.
  const arms = typing
    ? `M ${x - 104} 318 C ${x - 114} 362, ${x - 84} 394, ${x - 50} ${DESK - 4} M ${x + 104} 318 C ${x + 114} 362, ${x + 84} 394, ${x + 50} ${DESK - 4}`
    : `M ${x - 104} 318 C ${x - 118} 350, ${x - 118} 380, ${x - 112} ${DESK} M ${x + 104} 318 C ${x + 118} 350, ${x + 118} 380, ${x + 112} ${DESK}`;
  return (
    <g {...style} fill="none" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round">
      <circle cx={x} cy={202} r={50} />
      <path d={`M ${x - 20} 252 L ${x - 18} 270 M ${x + 20} 252 L ${x + 18} 270`} />
      <path d={`M ${x - 132} ${DESK} C ${x - 132} 320, ${x - 92} 278, ${x} 274 C ${x + 92} 278, ${x + 132} 320, ${x + 132} ${DESK}`} />
      <path d={arms} />
      {typing && (
        <>
          <ellipse cx={x - 40} cy={DESK - 3} rx={14} ry={6} />
          <ellipse cx={x + 40} cy={DESK - 3} rx={14} ry={6} />
          <path d={`M ${x - 84} ${DESK + 14} h 168`} strokeWidth={2} />
        </>
      )}
    </g>
  );
}
export function InferredScene({ facts }: { facts: Fact[] }) {
  const get = (key: string) => facts.find((f) => f.key === key);
  const desk = get("at_desk");
  const typing = get("typing");
  const other = get("other_person");
  const deskStyle = strokeFor(desk);
  const present = desk?.value === "yes" && deskStyle;
  const away = desk?.value === "no" && deskStyle;
  const typingNow = typing?.value === "yes" && typing.status !== "unknown";
  const otherStyle = other?.value === "yes" ? strokeFor(other) : null;

  const lines: string[] = [];
  for (const f of [desk, typing, other]) {
    if (!f) continue;
    lines.push(f.status === "unknown" ? `${f.title}: cannot tell` : `${valueLabel(f.key, f.value)} ${Math.round(f.probability * 100)}%, ${STATUS_LABEL[f.status].toLowerCase()}`);
  }

  return (
    <div className="inferred-scene">
      <svg viewBox={`0 ${TOP} ${W} ${BOTTOM - TOP}`} role="img" aria-label={`What Pramana believes the camera would show: ${lines.join("; ")}`}>
        {/* the far edge of the desk: the camera's usual view */}
        <path d={`M 0 ${DESK} L ${W} ${DESK}`} className="sketch-desk" />
        {present && <SeatedPerson x={W / 2} typing={!!typingNow} style={present} />}
        {away && (
          <g {...away} fill="none" strokeWidth={3} strokeLinecap="round">
            {/* an empty chair back */}
            <path d={`M ${W / 2 - 110} ${DESK} L ${W / 2 - 110} 250 Q ${W / 2} 226 ${W / 2 + 110} 250 L ${W / 2 + 110} ${DESK}`} />
          </g>
        )}
        {otherStyle && (
          <g {...otherStyle} fill="none" strokeWidth={2.5} strokeLinecap="round">
            <circle cx={540} cy={150} r={34} />
            <path d="M 480 300 C 480 230, 505 200, 540 196 C 575 200, 600 230, 600 300" />
          </g>
        )}
      </svg>
      <div className="inferred-caption">
        <b>Inferred view, not a camera image</b>
        <span>{lines.join(" · ") || "Nothing known well enough to draw"}</span>
      </div>
    </div>
  );
}
