import type { MessageArgs, MessageKey } from '@/i18n';
import type { AreaPoint, WatchedHours } from '@/types';

/*  The rules for drawing a restricted zone or a work station, in one place so
 *  the console's editor and the phone's editor cannot drift (spec 030).
 *
 *  Nothing here draws anything or says a word: it decides what is true about a
 *  shape and which sentence is owed when Save is off. The wording lives in
 *  `i18n`; the keys are returned as strings. Geometry is fractions of the
 *  picture, never pixels (rule 6). The numbers match `engine/vg/areas.py`.
 */

/** The three rules a shape must meet. The engine checks the same three and
 *  refuses with a plain reason; this only tells the person sooner, so Save
 *  stays off until the shape can possibly be accepted. */
export const MIN_AREA_FRACTION = 0.002;

export type AreaShapeProblem = 'few' | 'crossing' | 'sliver';

/** The design's number boxes (alert delay in seconds, station limit in
 *  minutes) stop at 120. Exported so a page's own readiness check agrees. */
export const MAX_MINUTES_OR_SECONDS = 120;

function area(points: AreaPoint[]): number {
  let sum = 0;
  points.forEach((p, i) => {
    const q = points[(i + 1) % points.length];
    sum += p.x * q.y - q.x * p.y;
  });
  return Math.abs(sum) / 2;
}

function orient(a: AreaPoint, b: AreaPoint, c: AreaPoint): number {
  return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
}

/** Do the two segments cross properly (not merely share an end)? */
function segmentsCross(a: AreaPoint, b: AreaPoint, c: AreaPoint, d: AreaPoint): boolean {
  const o1 = orient(a, b, c);
  const o2 = orient(a, b, d);
  const o3 = orient(c, d, a);
  const o4 = orient(c, d, b);
  return o1 * o2 < 0 && o3 * o4 < 0;
}

function crosses(points: AreaPoint[]): boolean {
  const n = points.length;
  for (let i = 0; i < n; i += 1) {
    for (let j = i + 1; j < n; j += 1) {
      if (j === i + 1 || (i === 0 && j === n - 1)) continue;   // neighbours
      if (segmentsCross(points[i], points[(i + 1) % n], points[j], points[(j + 1) % n])) {
        return true;
      }
    }
  }
  return false;
}

/** What is wrong with the shape, or null. Order is the order a person fixes
 *  them in: enough points first. */
export function shapeProblem(points: AreaPoint[]): AreaShapeProblem | null {
  if (points.length < 3) return 'few';
  if (crosses(points)) return 'crossing';
  if (area(points) < MIN_AREA_FRACTION) return 'sliver';
  return null;
}

/** A tap or click inside the picture's rectangle, as a point in fractions of
 *  the picture (0..1, four decimals). Null when the rectangle has no size.
 *  Clamped, because the wire type refuses anything outside 0..1. */
export function pointFromTap(
  box: { left: number; top: number; width: number; height: number },
  clientX: number,
  clientY: number,
): AreaPoint | null {
  if (box.width <= 0 || box.height <= 0) return null;
  const x = Math.min(1, Math.max(0, (clientX - box.left) / box.width));
  const y = Math.min(1, Math.max(0, (clientY - box.top) / box.height));
  return { x: Number(x.toFixed(4)), y: Number(y.toFixed(4)) };
}

/** Are the custom hours complete? A zone may run past midnight (from and to
 *  only have to differ); a station or a room is timed inside one day (from
 *  before to). */
export function customHoursOk(kind: 'zone' | 'station' | 'room', watched: WatchedHours): boolean {
  return watched.mode !== 'custom'
    || (!!watched.from && !!watched.to
      && (kind === 'zone' ? watched.from !== watched.to : watched.from < watched.to));
}

/** "20:00" as "8:00 PM" (Arabic: "8:00 م"), the style used everywhere else. */
export function clock12(hhmm: string, language: string): string {
  const [h, m] = hhmm.split(':');
  const n = Number(h);
  if (!Number.isFinite(n) || m === undefined) return hhmm;
  const pm = n >= 12;
  const suffix = language === 'ar' ? (pm ? 'م' : 'ص') : (pm ? 'PM' : 'AM');
  return `${n % 12 || 12}:${m} ${suffix}`;
}

/** Why Save is off, as a word key and its arguments, in the order a person
 *  fixes things: picture, name, points, shape, hours, the page's own fields.
 *  Null means it can be saved. */
export function areaMissingKey(input: {
  kind: 'zone' | 'station' | 'room';
  hasPicture: boolean;
  name: string;
  problem: AreaShapeProblem | null;
  pointCount: number;
  customOk: boolean;
  extraReady: boolean;
}): { key: MessageKey; args?: MessageArgs } | null {
  if (!input.hasPicture) return { key: 'area.editor.needPicture' };
  if (!input.name.trim()) return { key: 'area.editor.needName' };
  if (input.problem === 'few') return { key: 'area.editor.needPoints', args: { n: input.pointCount } };
  if (input.problem === 'crossing') return { key: 'area.editor.crossing' };
  if (input.problem === 'sliver') return { key: 'area.editor.sliver' };
  if (!input.customOk) {
    return { key: input.kind === 'zone' ? 'area.editor.needHours' : 'area.editor.needHoursStation' };
  }
  if (!input.extraReady) return { key: 'area.editor.needExtra' };
  return null;
}
