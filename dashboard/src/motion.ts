// Motion helpers. One easing curve everywhere (also in styles.css as --ease), and nothing moves
// for people who ask their system for reduced motion.

import { useEffect, useRef, useState } from "react";

const reduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// cubic-bezier(0.22, 1, 0.36, 1), close to an ease-out-quint
const ease = (x: number) => 1 - Math.pow(1 - x, 4);

/** A number that glides to its new value instead of jumping (probabilities, levels). */
export function useTween(target: number, ms = 450): number {
  const [value, setValue] = useState(target);
  const from = useRef(target);
  const shown = useRef(target);
  useEffect(() => {
    if (reduced() || Math.abs(target - shown.current) < 1e-4) {
      shown.current = target;
      setValue(target);
      return;
    }
    from.current = shown.current;
    const start = performance.now();
    let frame = 0;
    const step = () => {
      // read the clock here: a frame's own timestamp can be earlier than `start`
      const k = Math.min(1, Math.max(0, (performance.now() - start) / ms));
      shown.current = from.current + (target - from.current) * ease(k);
      setValue(shown.current);
      if (k < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [target, ms]);
  return value;
}

/** True for a moment after `key` changes (used to mark a fact whose status just changed). */
export function useChanged(key: string, ms = 1600): boolean {
  const [changed, setChanged] = useState(false);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    setChanged(true);
    const timer = window.setTimeout(() => setChanged(false), ms);
    return () => window.clearTimeout(timer);
  }, [key, ms]);
  return changed;
}
