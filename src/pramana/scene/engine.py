"""The scene engine: fuses whichever sensors are available into facts with honest status.

For every state, a hidden-Markov filter carries a belief over the state's values:

1. **Predict.** The belief drifts toward the long-run prior at a rate set by how long the state
   usually lasts (its dwell times), so old evidence fades at the speed the world changes.
2. **Update.** Each available sensor adds its log-likelihoods, weighted by its health
   (OK 1, DEGRADED 0.5, FAILED 0) and by trust that is rebuilt gradually after a recovery.
3. **Judge.** An evidence-based interval around the top probability widens as evidence ages.
   The fact is *observed* if healthy direct sensors support it now, *inferred* if only other
   sensors do, *remembered* if no sensor does but the memory is still decisive, and *unknown*
   when the interval no longer separates the values.

When a sensor that observes a state directly comes back, the engine compares what it inferred
during the outage with what is observed again (revalidation).
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from ..types import Status
from .evidence import DEFAULT_MODELS, EvidenceModel, Observations
from .states import CONFIRMATION, STATES, StateSpec, hedge_word

HEALTH_WEIGHT = {Status.OK: 1.0, Status.DEGRADED: 0.5, Status.FAILED: 0.0}
# Consecutive outputs of one sensor are not independent (sound and motion windows overlap by
# 75%), so each step only counts the share of a sensor's evidence that is new.
EVIDENCE_TIME_S = {"camera": 1.0, "microphone": 2.0, "phone": 2.0}
# Speech changes fastest of all states. Counting a quarter of each sound window, a one-second
# "hello" never reached 50%: on s2, talking took 2-3 s to be picked up although the sound model
# heard speech at once (Day 4). Speech evidence counts half of each window instead.
EVIDENCE_TIME_FOR = {("speaking", "microphone"): 1.0}
BELIEF_FLOOR = 0.002  # no value is ever ruled out completely, so changes are picked up quickly
Z = 1.64  # two-sided 90% interval
KAPPA_0 = 2.0  # evidence concentration with no evidence at all
TRUST_START = 0.5  # trust in a sensor right after it recovers
TRUST_RAMP_S = 2.0  # time for trust to return to 1
MIN_EVIDENCE = 0.1  # weaker indirect evidence than this cannot make a fact "inferred"
INFERRED_HOLD_S = 2.0  # stays inferred this long after supporting evidence (no flickering)
DECIDE_AT = 0.5  # a fact becomes unknown when its interval reaches below this...
UNDECIDE_AT = 0.55  # ...and needs to clear this to be decided again (no flickering)
REVALIDATE_WITHIN_S = 5.0  # a recovered sensor must confirm or contradict within this time


@dataclass
class Contribution:
    sensor: str
    loglik: np.ndarray
    text: str
    weight: float

    @property
    def strength(self) -> float:
        return self.weight * float(self.loglik.max() - self.loglik.min())


@dataclass
class Fact:
    key: str
    title: str
    value: str
    probability: float
    probabilities: dict[str, float]
    interval: tuple[float, float]
    status: str
    statement: str
    evidence: list[dict]
    unavailable: list[str]  # sensors for this state that have failed
    silent: list[str]  # working sensors with nothing relevant to say right now
    since: float
    last_observed: float | None

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "title": self.title,
            "value": self.value,
            "probability": round(self.probability, 4),
            "probabilities": {k: round(v, 4) for k, v in self.probabilities.items()},
            "interval": [round(self.interval[0], 4), round(self.interval[1], 4)],
            "status": self.status,
            "statement": self.statement,
            "evidence": self.evidence,
            "unavailable": self.unavailable,
            "silent": self.silent,
            "since": self.since,
            "last_observed": self.last_observed,
        }

    def compact(self) -> dict:
        return {
            "v": self.value,
            "p": round(self.probability, 4),
            "lo": round(self.interval[0], 4),
            "hi": round(self.interval[1], 4),
            "st": self.status,
            "src": [e["sensor"] for e in self.evidence],
        }

    def trace(self) -> dict:
        """What the dashboard's history of this fact needs from one step."""
        return {
            "pv": {k: round(v, 3) for k, v in self.probabilities.items()},
            "ev": [[e["sensor"], e["ll"]] for e in self.evidence],
        }


def transition_matrix(spec: StateSpec, dt: float) -> np.ndarray:
    """Per-step transition probabilities from mean dwell times.

    A state leaves value i with probability 1 - exp(-dt / dwell_i) per step; where it goes is
    split in proportion to ``spec.prior``.
    """
    k = len(spec.values)
    weights = np.array(spec.prior, dtype=float)
    matrix = np.zeros((k, k))
    for i in range(k):
        leave = 1.0 - math.exp(-dt / spec.dwell_s[i])
        others = weights.copy()
        others[i] = 0.0
        matrix[i] = leave * others / others.sum()
        matrix[i, i] = 1.0 - leave
    return matrix


def stationary(matrix: np.ndarray) -> np.ndarray:
    """Long-run share of time at each value: where the belief settles without evidence."""
    values, vectors = np.linalg.eig(matrix.T)
    pi = np.real(vectors[:, int(np.argmin(np.abs(values - 1.0)))])
    return pi / pi.sum()


@dataclass
class _Tracker:
    spec: StateSpec
    dt: float
    belief: np.ndarray = field(init=False)
    kappa: float = field(init=False, default=KAPPA_0)
    status: str = field(init=False, default="unknown")
    since: float = field(init=False, default=0.0)
    last_evidence: float | None = field(init=False, default=None)
    last_indirect: float | None = field(init=False, default=None)
    last_observed: float | None = field(init=False, default=None)
    last_observed_value: str | None = field(init=False, default=None)
    outage: dict | None = field(init=False, default=None)  # what was believed while not observed

    def __post_init__(self) -> None:
        self.transition = transition_matrix(self.spec, self.dt)
        self.belief = stationary(self.transition)

    def step(self, t: float, contributions: list[Contribution], ok_sensors: set[str]) -> tuple:
        spec = self.spec
        # 1. Predict: drift toward the prior at the speed the state usually changes.
        self.belief = self.belief @ self.transition
        self.kappa = KAPPA_0 + (self.kappa - KAPPA_0) * math.exp(-self.dt / spec.memory_s)
        # 2. Update with the weighted evidence of every available sensor.
        used = [c for c in contributions if c.weight > 0]
        if used:
            total = sum(c.weight * c.loglik for c in used)
            log_belief = np.log(np.maximum(self.belief, 1e-12)) + total
            log_belief -= log_belief.max()
            belief = np.exp(log_belief) / np.exp(log_belief).sum()
            belief = np.maximum(belief, BELIEF_FLOOR)
            self.belief = belief / belief.sum()
            self.kappa += 2.0 * sum(min(c.strength, 3.0) for c in used)
        contributing = {c.sensor for c in used}
        observed = any(d <= (contributing & ok_sensors) for d in spec.direct)
        # 3. Judge.
        top = int(np.argmax(self.belief))
        p = float(self.belief[top])
        half = Z * math.sqrt(max(p * (1.0 - p), 1e-6) / (self.kappa + 1.0))
        interval = (max(0.0, p - half), min(1.0, p + half))
        # Evidence that says something, split into what supports the current value and what
        # points the other way.
        current = [c for c in used if c.strength >= MIN_EVIDENCE]
        supporting = [c for c in current if int(np.argmax(c.loglik)) == top]
        against = [c for c in current if int(np.argmax(c.loglik)) != top]
        if observed or supporting:
            self.last_evidence = t
        if supporting and not observed:
            self.last_indirect = t
        threshold = UNDECIDE_AT if self.status == "unknown" else DECIDE_AT
        recently_inferred = (
            self.status == "inferred"
            and self.last_indirect is not None
            and t - self.last_indirect <= INFERRED_HOLD_S
        )
        if interval[0] < threshold:
            status = "unknown"
        elif observed:
            status = "observed"
        elif (supporting and not observed) or recently_inferred:
            status = "inferred"  # current indirect evidence; held briefly so it does not flicker
        else:
            status = "remembered"
        if status != self.status:
            self.status, self.since = status, t
        if observed:
            self.last_observed = t
            self.last_observed_value = spec.values[top]
        return top, p, interval, status, used, supporting, against


class SceneEngine:
    """Updates every state on a fixed time grid from perception records and sensor health."""

    def __init__(
        self,
        models: dict[str, dict[str, EvidenceModel]] | None = None,
        dt: float = 0.5,
        delay: float = 0.3,
    ) -> None:
        self.models = models or DEFAULT_MODELS
        self.dt = dt
        self.delay = delay  # wait this long after a grid time so that all its records have arrived
        self.reset()

    def reset(self) -> None:
        self.obs = Observations()
        self.trackers = {spec.key: _Tracker(spec, self.dt) for spec in STATES}
        self.next_t = self.dt
        self.facts: dict[str, Fact] = {}
        self.revalidations: deque[dict] = deque(maxlen=20)
        # The latest steps' probabilities and evidence (for the dashboard's fact history; not
        # part of the recorded scene records, which stay compact).
        self.details: deque[tuple[float, dict]] = deque(maxlen=16)
        # Every recovery check, scored for Pramana and for a system that keeps a failed
        # sensor's last reading (baseline B1): right, wrong, or (Pramana only) "cannot tell".
        # "changed" counts the checks where the world changed while the sensor was off (the
        # returning sensor sees something else than it last saw): the last reading is wrong
        # there by definition, so these are the checks that show what inference adds.
        self.scoreboard = {"pramana": {"right": 0, "wrong": 0, "cannot_tell": 0},
                           "last_reading": {"right": 0, "wrong": 0},
                           "changed": {"caught": 0, "missed": 0, "cannot_tell": 0}}  # fmt: skip
        self._health: dict[str, Status] = {}
        self._recovered_at: dict[str, float] = {}
        self._last_t = 0.0

    def add(self, record: dict) -> None:
        self.obs.add(record)

    def _trust(self, sensor: str, t: float) -> float:
        since = self._recovered_at.get(sensor)
        if since is None:
            return 1.0
        ramp = (t - since) / TRUST_RAMP_S
        return 1.0 if ramp >= 1.0 else TRUST_START + (1.0 - TRUST_START) * max(ramp, 0.0)

    def _track_health(self, health: dict[str, Status], t: float) -> None:
        for sensor, status in health.items():
            before = self._health.get(sensor)
            if before == Status.FAILED and status != Status.FAILED:
                self._recovered_at[sensor] = t
            self._health[sensor] = status

    def maybe_update(
        self, t: float, health: dict[str, Status] | Callable[[float], dict[str, Status]]
    ) -> list[dict]:
        """Run every grid step that is due at time ``t``; return the records produced.

        ``health`` is either the current health or a function giving the health at a step's
        time. The function form makes a live run and its replay agree exactly: both use the
        health at the step's own time, whatever moment the step happens to be computed at.
        """
        records = []
        while self.next_t <= t - self.delay:
            at = health(self.next_t) if callable(health) else health
            records.extend(self.update(self.next_t, at))
            self.next_t += self.dt
        return records

    def update(self, t: float, health: dict[str, Status]) -> list[dict]:
        self._last_t = t
        self._track_health(health, t)
        obs = self.obs.at(t)
        ok = {s for s, st in health.items() if st == Status.OK}
        records: list[dict] = []
        for spec in STATES:
            contributions = []
            for sensor, model in self.models.get(spec.key, {}).items():
                weight = HEALTH_WEIGHT.get(health.get(sensor, Status.FAILED), 0.0)
                window = EVIDENCE_TIME_FOR.get((spec.key, sensor), EVIDENCE_TIME_S[sensor])
                weight *= self._trust(sensor, t) * min(1.0, self.dt / window)
                if weight <= 0:
                    continue
                result = model(obs)
                if result is not None:
                    loglik, text = result
                    contributions.append(Contribution(sensor, np.asarray(loglik), text, weight))
            tracker = self.trackers[spec.key]
            previous_status = tracker.status
            top, p, interval, status, used, supporting, against = tracker.step(t, contributions, ok)
            fact = self._fact(
                spec, tracker, top, p, interval, status, used, supporting, against, health, t
            )
            revalidation = self._revalidate(spec, tracker, previous_status, fact, used, ok, t)
            if revalidation:
                self._score(revalidation)
                if revalidation["claimed"] is not None:  # Pramana claimed something to check
                    self.revalidations.append(revalidation)
                    records.append({"k": "r", **revalidation})
            self.facts[spec.key] = fact
        facts = {k: f.compact() for k, f in self.facts.items()}
        records.insert(0, {"k": "s", "t": t, "facts": facts})
        self.details.append((t, {k: f.trace() for k, f in self.facts.items()}))
        return records

    def _fact(
        self, spec, tracker, top, p, interval, status, used, supporting, against, health, t
    ) -> Fact:
        used_sensors = {c.sensor for c in used}
        available = {s for s in used_sensors if health.get(s) == Status.OK}
        missing_direct = []
        if not any(d <= available for d in spec.direct):
            # Name what is missing only when no direct way of observing the state is available.
            direct_sensors = sorted({s for d in spec.direct for s in d})
            missing_direct = [s for s in direct_sensors if s not in available]
        # Sensors that cannot help now (failed), and working ones with nothing relevant to say.
        unavailable = [s for s in spec.sensors if health.get(s, Status.FAILED) == Status.FAILED]
        silent = [s for s in spec.sensors if s not in used_sensors and s not in unavailable]
        evidence = [
            {"sensor": c.sensor, "text": c.text, "weight": round(c.weight, 2),
             "strength": round(c.strength, 2),
             "supports": bool(int(np.argmax(c.loglik)) == top),  # for or against the value
             # weighted log-likelihood per value (0 for the value it favours most), so the
             # dashboard can show how this evidence bore on any value, not just the current one
             "ll": [round(float(x), 3) for x in c.weight * (c.loglik - c.loglik.max())]}
            for c in sorted(used, key=lambda c: -c.strength)
        ]  # fmt: skip
        statement = self._statement(
            spec, status, top, p, supporting, against, missing_direct, tracker, t
        )
        return Fact(
            key=spec.key,
            title=spec.title,
            value=spec.values[top],
            probability=p,
            probabilities={v: float(tracker.belief[i]) for i, v in enumerate(spec.values)},
            interval=interval,
            status=status,
            statement=statement,
            evidence=evidence,
            unavailable=unavailable,
            silent=silent,
            since=tracker.since,
            last_observed=tracker.last_observed,
        )

    @staticmethod
    def _statement(spec, status, top, p, supporting, against, missing_direct, tracker, t) -> str:
        senses = [CONFIRMATION[s] for s in missing_direct]
        missing = f"{' and '.join(senses).capitalize()} confirmation unavailable." if senses else ""
        if status == "observed":
            return spec.certain[top]
        if status == "unknown":
            return f"{spec.unknown} {missing}".strip()
        hedge = hedge_word(p)
        strongest = max(supporting, key=lambda c: c.strength) if supporting else None
        options = spec.hedged[top]
        template = options.get(strongest.sensor, options["*"]) if strongest else options["*"]
        sentence = template.format(hedge=hedge, Hedge=hedge.capitalize())
        if status == "inferred" and strongest is not None:
            return f"{strongest.text} {sentence} {missing}".strip()
        age = t - tracker.last_evidence if tracker.last_evidence is not None else 0.0
        when = "Last evidence just now." if age < 1.0 else f"Last evidence {age:.0f} s ago."
        if against:
            other = max(against, key=lambda c: c.strength)
            when += f" New evidence points the other way: {other.text[0].lower()}{other.text[1:]}"
        return f"{sentence} {when} {missing}".strip()

    @staticmethod
    def _revalidate(spec, tracker, previous_status, fact, used, ok, t) -> dict | None:
        """Compare what was inferred during an outage with what returning sensors observe.

        The comparison uses only the returning direct sensors' own evidence (a majority over the
        first three steps, or whatever arrived within 5 s), not the fused belief, which still
        contains the inference being checked.
        """
        outage = tracker.outage
        sensors_down = not any(d <= ok for d in spec.direct)
        if previous_status == "observed" and sensors_down and outage is None:
            tracker.outage = outage = {"started": t, "value": None, "status": None, "votes": [],
                                       "kept": tracker.last_observed_value}  # fmt: skip
        if outage is None:
            return None
        if outage.get("back") is None and fact.status in ("inferred", "remembered"):
            outage.update(value=fact.value, status=fact.status)
        direct = [d for d in spec.direct if d <= ({c.sensor for c in used} & ok)]
        if direct:
            outage.setdefault("back", t)
            own = sum(c.loglik for c in used if any(c.sensor in d for d in direct))
            outage["votes"].append(spec.values[int(np.argmax(own))])
        back = outage.get("back")
        if back is None:
            if t - outage["started"] > 600:
                tracker.outage = None  # very long outages are not revalidated
            return None
        if len(outage["votes"]) < 3 and t - back < REVALIDATE_WITHIN_S:
            return None
        tracker.outage = None
        if not outage["votes"]:
            return None
        votes = outage["votes"]
        observed = max(set(votes), key=votes.count)
        kept = outage.get("kept")
        # ``claimed`` is None when Pramana said "cannot tell" for the whole outage: such checks
        # only count on the scoreboard (they are not listed as confirmed or corrected).
        return {
            "t": t,
            "state": spec.key,
            "title": spec.title,
            "claimed": outage["value"],
            "claimed_status": outage["status"],
            "observed": observed,
            "confirmed": outage["value"] == observed if outage["value"] is not None else None,
            "outage_s": round(back - outage["started"], 2),
            "kept": kept,
            "kept_right": kept == observed if kept is not None else None,
        }

    def _score(self, check: dict) -> None:
        mine = self.scoreboard["pramana"]
        if check["claimed"] is None:
            mine["cannot_tell"] += 1
        else:
            mine["right" if check["confirmed"] else "wrong"] += 1
        if check["kept_right"] is not None:
            self.scoreboard["last_reading"]["right" if check["kept_right"] else "wrong"] += 1
        if check["kept_right"] is False:
            changed = self.scoreboard["changed"]
            if check["claimed"] is None:
                changed["cannot_tell"] += 1
            else:
                changed["caught" if check["confirmed"] else "missed"] += 1

    def reliability(self, t: float | None = None) -> dict[str, dict]:
        """How much each sensor's evidence counts now: its health weight times the trust that
        is rebuilt after a recovery (R2)."""
        t = self._last_t if t is None else t
        out = {}
        for sensor, status in self._health.items():
            health, trust = HEALTH_WEIGHT.get(status, 0.0), self._trust(sensor, t)
            out[sensor] = {"weight": round(health * trust, 3), "health": health,
                           "trust": round(trust, 3)}  # fmt: skip
        return out

    def snapshot(self) -> dict:
        return {
            "facts": [self.facts[s.key].to_dict() for s in STATES if s.key in self.facts],
            "revalidations": list(self.revalidations)[-6:],
            "reliability": self.reliability(),
            "scoreboard": {k: dict(v) for k, v in self.scoreboard.items()},
        }


__all__ = ["REVALIDATE_WITHIN_S", "SceneEngine", "transition_matrix"]
