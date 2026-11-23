import { useEffect, useMemo, useRef, useState } from 'react';
import type { DetectionBox } from '@/types';

/** Smooth detection boxes, in the browser only.
 *
 *  Mohamed, 15 Nov 2026: boxes jumped. The engine runs each model a few times
 *  a second and the console asks more often than that, so a box sat still
 *  through several identical answers and then slid to its next place in one
 *  poll's time (~0.1 s) - which reads as a jump. More engine work is not the
 *  answer: this ships on a Jetson. So the browser does it:
 *
 *    - **Slide over the real update interval.** The time between answers that
 *      actually CHANGED is measured, and each box glides over that, so it is
 *      always on its way to the latest place the engine reported instead of
 *      waiting and snapping.
 *    - **Hold, then fade, never blink.** The detector misses a body on about
 *      one frame in twelve (measured on the clip, 15 Nov 2026). A box the
 *      engine stops sending is held where it was for HOLD_MS, then fades out
 *      over FADE_MS. If it comes back in that time it is the same box again,
 *      so one missed analysis is neither a blink nor a dim.
 *
 *  Nothing here is a guess about where somebody is: a box only ever moves
 *  towards a position the engine sent, and a fading box is drawn going away.
 *  Counts, lists and `onBoxes` keep using the engine's own boxes; only the
 *  drawing uses these. Matching is by position (and the engine's track id
 *  when there is one) - it never looks at who anybody is. */

/** How long a box the engine stopped sending is held, at full strength, before
 *  it starts to fade: long enough to cover one or two missed analyses, short
 *  enough that a person who really left is not shown for long. */
export const HOLD_MS = 300;

/** How long it then takes to fade out. */
export const FADE_MS = 350;

/** The glide is the measured update interval, kept inside these bounds: never
 *  slower than a second (a box must not drift behind a person for long), never
 *  faster than a tenth (that is a snap). */
const GLIDE_MIN_MS = 100;
const GLIDE_MAX_MS = 1_000;
const GLIDE_START_MS = 300;

export interface SmoothBox extends DetectionBox {
  /** Stays with the same box from answer to answer: a React key. */
  key: string;
}

interface Kept {
  key: string;
  box: DetectionBox;
  /** performance.now() when the engine stopped sending it, else null. */
  goneAt: number | null;
}

function sameKind(a: DetectionBox, b: DetectionBox): boolean {
  return (a.kind ?? 'person') === (b.kind ?? 'person');
}

function iou(a: DetectionBox, b: DetectionBox): number {
  const ix = Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x));
  const iy = Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
  const inter = ix * iy;
  const union = a.w * a.h + b.w * b.h - inter;
  return union > 0 ? inter / union : 0;
}

function centreCost(a: DetectionBox, b: DetectionBox): number {
  const dx = a.x + a.w / 2 - (b.x + b.w / 2);
  const dy = a.y + a.h / 2 - (b.y + b.h / 2);
  return Math.hypot(dx, dy) / Math.max(a.w, a.h, b.w, b.h, 0.001);
}

/** Same geometry and the same things to say: the engine has not re-analysed. */
function sameAnswer(a: DetectionBox[], b: DetectionBox[]): boolean {
  if (a.length !== b.length) return false;
  return a.every((x, i) => {
    const y = b[i];
    return x.x === y.x && x.y === y.y && x.w === y.w && x.h === y.h
      && x.label === y.label && x.color === y.color
      // Which drawn areas the feet are in: a step over a line with the box
      // itself unchanged is still a new answer.
      && (x.zoneIds ?? []).join() === (y.zoneIds ?? []).join();
  });
}

/** Pairs each new box with the box it continues, or a fresh key. */
function follow(before: Kept[], boxes: DetectionBox[], next: () => string): {
  keys: string[];
  taken: Set<string>;
} {
  const keys: (string | undefined)[] = boxes.map(() => undefined);
  const taken = new Set<string>();

  // The engine's own identity first.
  boxes.forEach((b, i) => {
    if (!b.trackId) return;
    const same = before.find((k) => k.box.trackId === b.trackId && !taken.has(k.key));
    if (same) {
      keys[i] = same.key;
      taken.add(same.key);
    }
  });

  // The rest by overlap, then by how near the centres are.
  const pairs: { i: number; k: Kept; cost: number }[] = [];
  boxes.forEach((b, i) => {
    if (keys[i]) return;
    for (const k of before) {
      if (taken.has(k.key) || !sameKind(k.box, b)) continue;
      if (k.box.trackId && b.trackId && k.box.trackId !== b.trackId) continue;
      const overlap = iou(k.box, b);
      const dist = centreCost(k.box, b);
      if (overlap >= 0.2 || dist < 0.6) pairs.push({ i, k, cost: dist - overlap });
    }
  });
  pairs.sort((a, b) => a.cost - b.cost);
  for (const p of pairs) {
    if (keys[p.i] || taken.has(p.k.key)) continue;
    keys[p.i] = p.k.key;
    taken.add(p.k.key);
  }

  return { keys: keys.map((k) => k ?? next()), taken };
}

export function useSmoothBoxes(raw: DetectionBox[] | null): {
  boxes: SmoothBox[];
  glideMs: number;
} {
  const kept = useRef<Kept[]>([]);
  const counter = useRef(0);
  const lastRaw = useRef<DetectionBox[] | null>(null);
  const lastChange = useRef<number | null>(null);
  const glide = useRef(GLIDE_START_MS);
  // Bumped to drop a faded box when no new answer arrives to do it.
  const [tick, setTick] = useState(0);
  // React's double render (StrictMode) must not run the pass twice.
  const cache = useRef<{ raw: DetectionBox[] | null; tick: number; out: SmoothBox[] } | null>(null);

  const out = useMemo(() => {
    if (cache.current && cache.current.raw === raw && cache.current.tick === tick) {
      return cache.current.out;
    }
    const now = performance.now();

    if (raw === null) {
      // Not polling at all (off screen, paused, a tile that did not ask):
      // nothing is drawn, and nothing is left fading.
      kept.current = [];
      lastRaw.current = null;
      lastChange.current = null;
      cache.current = { raw, tick, out: [] };
      return cache.current.out;
    }

    if (raw !== lastRaw.current) {
      const changed = lastRaw.current === null || !sameAnswer(lastRaw.current, raw);
      lastRaw.current = raw;
      if (changed) {
        if (lastChange.current !== null) {
          const gap = now - lastChange.current;
          // Smoothed, so one slow answer does not make every box crawl.
          const next = glide.current * 0.7 + gap * 0.3;
          glide.current = Math.min(GLIDE_MAX_MS, Math.max(GLIDE_MIN_MS, next));
        }
        lastChange.current = now;

        const { keys, taken } = follow(kept.current, raw, () => `s${counter.current++}`);
        const live: Kept[] = raw.map((box, i) => ({ key: keys[i], box, goneAt: null }));
        const fading: Kept[] = kept.current
          .filter((k) => !taken.has(k.key))
          .map((k) => ({ ...k, goneAt: k.goneAt ?? now }));
        kept.current = [...live, ...fading];
      }
    }

    kept.current = kept.current.filter(
      (k) => k.goneAt === null || now - k.goneAt < HOLD_MS + FADE_MS,
    );
    const result = kept.current.map((k) => ({
      ...k.box,
      key: k.key,
      leaving: k.goneAt !== null && now - k.goneAt >= HOLD_MS ? true : undefined,
    }));
    cache.current = { raw, tick, out: result };
    return result;
  }, [raw, tick]);

  // A held box starts fading, and a faded one leaves, on time even when the
  // next answer is slow to come.
  const waiting = kept.current.some((k) => k.goneAt !== null);
  useEffect(() => {
    if (!waiting) return;
    const now = performance.now();
    const next = Math.min(...kept.current
      .filter((k) => k.goneAt !== null)
      .map((k) => {
        const age = now - (k.goneAt as number);
        return age < HOLD_MS ? HOLD_MS - age : HOLD_MS + FADE_MS - age;
      }));
    const timer = setTimeout(() => setTick((n) => n + 1), Math.max(16, next));
    return () => clearTimeout(timer);
  }, [waiting, out]);

  return { boxes: out, glideMs: Math.round(glide.current) };
}
