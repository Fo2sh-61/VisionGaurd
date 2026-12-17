import type { Translate } from '@/app/LanguageContext';
import { formatCount } from '@/services/format';
import type { Language, MessageKey } from '@/i18n';
import type { Room, RoomDay, RoomRange, RoomSegment, RoomState, Tone } from '@/types';

/** What the Rooms page decides and says, once (spec 038, slice 2). Pure sums
 *  and strings, no markup.
 *
 *  Rules that keep it honest (AGENTS.md): a count is a RANGE, never one number
 *  the engine did not give (rule 5); a missing number is a dash or "not
 *  measured yet", never 0 (rule 4); below target is information only, the room
 *  stays OK; "not watched" and "no one seen" are different things and look
 *  different. */

/** Left-to-right isolates: "4–6" and "1 : 2" keep their order in Arabic. */
const LTR = (s: string): string => `⁦${s}⁩`;

export const roomTone = (state: RoomState): Tone =>
  state === 'withTeacher' ? 'good'
    : state === 'alone' ? 'bad'
      : state === 'cantConfirm' ? 'warn'
        : 'neutral';

/** "4–6", or "5" when both ends are the same. */
export function rangeText(range: RoomRange | null | undefined, language: Language): string | null {
  if (!range) return null;
  const lo = formatCount(range.lo, language);
  return LTR(range.hi === range.lo ? lo : `${lo}–${formatCount(range.hi, language)}`);
}

/** "m:ss" - a clock, so the digits stay Latin. */
export function minSec(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/** A live count-up: "m:ss", and "h:mm:ss" from an hour on. Digits stay Latin. */
export function clockSince(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  if (s < 3600) return minSec(s);
  return `${Math.floor(s / 3600)}:${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}

export const secondsSince = (at: { utc: string } | null | undefined, nowMs: number): number | null => {
  if (!at) return null;
  const then = Date.parse(at.utc);
  return Number.isFinite(then) ? Math.max(0, (nowMs - then) / 1000) : null;
};

/** Over places only when even the LOW end is over: a range that might be over
 *  is not said to be. */
export const overPlaces = (room: Room): boolean => !!room.children && room.children.lo > room.places;

/** Children per teacher as a range, "1 : 2–3". Null with no staff face
 *  matched: that is "no ratio", never "1 : all of them". */
export function ratioText(room: Room, language: Language): string | null {
  const staff = room.sources.staffByFace;
  if (!room.children || !staff) return null;
  const lo = Math.round(room.children.lo / staff);
  const hi = Math.max(lo, Math.round(room.children.hi / staff));
  return LTR(`1 : ${rangeText({ lo, hi }, language)}`);
}

export function whyText(room: Room, t: Translate): string {
  switch (room.whyNot) {
    case 'paused': return t('v2.rooms.whyPaused');
    case 'outsideHours': return t('v2.rooms.whyOutsideHours');
    case 'cameraOffline': return t('v2.rooms.whyCameraOffline');
    case 'featureOff': return t('v2.rooms.whyFeatureOff');
    case 'detectorStopped': return t('v2.rooms.whyDetectorStopped');
    case 'starting': return t('v2.rooms.whyStarting');
    default: return t('v2.rooms.stateNotWatched');
  }
}

/** The chip on a card: the state, with the live "alone for 0:45". */
export function chipText(room: Room, t: Translate, nowMs: number): string {
  switch (room.state) {
    case 'withTeacher': return t(room.teacherBy === 'model' ? 'v2.rooms.stateAdult'
      : room.teacherBy === 'face' ? 'v2.rooms.stateWith' : 'v2.rooms.stateWithNeutral');
    case 'alone': {
      const s = secondsSince(room.since, nowMs);
      return s === null ? t('v2.rooms.stateAloneBare') : t('v2.rooms.stateAlone', { d: minSec(s) });
    }
    case 'cantConfirm': {
      const s = secondsSince(room.since, nowMs);
      return s === null ? t('v2.rooms.stateCant') : t('v2.rooms.stateCantFor', { t: LTR(clockSince(s)) });
    }
    case 'noOneSeen': return t('v2.rooms.stateNoOne');
    default: return t('v2.rooms.stateNotWatched');
  }
}

export type RoomFilter = 'all' | 'attention' | 'ok' | 'alone' | 'cantConfirm' | 'below' | 'notWatched';

export function roomTotals(rooms: Room[]) {
  return {
    ok: rooms.filter((r) => r.state === 'withTeacher').length,
    alone: rooms.filter((r) => r.state === 'alone').length,
    cant: rooms.filter((r) => r.state === 'cantConfirm').length,
    below: rooms.filter((r) => r.belowTarget).length,
    notWatched: rooms.filter((r) => r.state === 'notWatched').length,
  };
}

/** One rule for "OK": a teacher is with the children. Below target does not
 *  change it (owner, 15 Dec), so the tile and the chip always agree. */
export function matchesFilter(room: Room, filter: RoomFilter): boolean {
  switch (filter) {
    case 'ok': return room.state === 'withTeacher';
    case 'alone': return room.state === 'alone';
    case 'cantConfirm': return room.state === 'cantConfirm';
    case 'below': return room.belowTarget;
    case 'notWatched': return room.state === 'notWatched';
    case 'attention': return room.state === 'alone' || room.state === 'cantConfirm';
    default: return true;
  }
}

/** Minutes with a teacher, minutes alone and how many times, from today's
 *  segments. An open segment runs to now. */
export function todayTotals(room: Room, nowMs: number) {
  let withSeconds = 0;
  let aloneSeconds = 0;
  let aloneEpisodes = 0;
  for (const s of room.today) {
    const a = Date.parse(s.start.utc);
    const b = s.end ? Date.parse(s.end.utc) : nowMs;
    const d = Number.isFinite(a) && Number.isFinite(b) ? Math.max(0, (b - a) / 1000) : 0;
    if (s.state === 'withTeacher') withSeconds += d;
    if (s.state === 'alone') { aloneSeconds += d; aloneEpisodes += 1; }
  }
  return { withSeconds, aloneSeconds, aloneEpisodes };
}

export const agreementKey = (a: Room['sources']['agreement']): MessageKey =>
  a === 'agree' ? 'v2.rooms.agree'
    : a === 'differ' ? 'v2.rooms.differ'
      : a === 'oneSource' ? 'v2.rooms.agreeOne'
        : 'v2.rooms.agreeNone';

/* ---------- today's strip ---------- */

/** A stretch of the day: what the room was, or why there is no record. */
export type BarKind = RoomState | 'later' | 'none';

export interface DayBar {
  kind: BarKind;
  /** Fractions 0..1 of the day. */
  left: number;
  width: number;
  fromMs: number;
  toMs: number;
}

export interface DaySpan {
  start: number;
  end: number;
  /** The site's offset, for writing the times. */
  offset: number;
}

const minutesOf = (hhmm: string | null | undefined): number | null => {
  const m = /^(\d{1,2}):(\d{2})$/.exec(hhmm ?? '');
  return m ? Number(m[1]) * 60 + Number(m[2]) : null;
};

export const segmentOffset = (room: Room): number =>
  room.since?.tzOffsetMinutes ?? room.today[0]?.start.tzOffsetMinutes ?? 0;

/** The room's watched day as real times: its own custom hours, or the
 *  nursery's. Null when the hours are not known (then the strip uses the
 *  segments alone and draws no "later today"). */
export function daySpan(
  room: Room, hours: { from: string; to: string } | null, nowMs: number,
): DaySpan | null {
  const w = room.watched;
  const range = w.mode === 'custom' ? { from: w.from, to: w.to } : w.mode === 'working' ? hours : null;
  const a = minutesOf(range?.from);
  const b = minutesOf(range?.to);
  if (a === null || b === null || b <= a) return null;
  const offset = segmentOffset(room);
  const midnight = Math.floor((nowMs + offset * 60_000) / 86_400_000) * 86_400_000 - offset * 60_000;
  return { start: midnight + a * 60_000, end: midnight + b * 60_000, offset };
}

/** Today's strip. Time the engine has no record of, after it started
 *  recording, is "not watched" (an outage is visible, N2-FR-006); before the
 *  first record it is plain grey; after now it is "later today". */
export function dayBars(room: Room, span: DaySpan | null, nowMs: number): DayBar[] {
  const segs: RoomSegment[] = [...room.today].sort((x, y) => Date.parse(x.start.utc) - Date.parse(y.start.utc));
  const times = segs.map((s) => ({
    state: s.state,
    a: Date.parse(s.start.utc),
    b: s.end ? Date.parse(s.end.utc) : nowMs,
  })).filter((s) => Number.isFinite(s.a) && Number.isFinite(s.b));
  const start = span?.start ?? times[0]?.a;
  const end = span?.end ?? Math.max(nowMs, ...times.map((s) => s.b));
  if (start === undefined || end <= start) return [];
  const total = end - start;
  const bars: DayBar[] = [];
  const push = (kind: BarKind, a: number, b: number) => {
    const from = Math.max(a, start);
    const to = Math.min(b, end);
    if (to <= from) return;
    bars.push({ kind, left: (from - start) / total, width: (to - from) / total, fromMs: from, toMs: to });
  };
  let cursor = start;
  times.forEach((s, i) => {
    if (s.a > cursor) push(i === 0 ? 'none' : 'notWatched', cursor, s.a);
    push(s.state, s.a, s.b);
    cursor = Math.max(cursor, s.b);
  });
  if (nowMs > cursor && times.length > 0) push('notWatched', cursor, Math.min(nowMs, end));
  push('later', Math.max(cursor, Math.min(nowMs, end)), end);
  return bars;
}

/* ---------- history ---------- */

/** The average share of the time a teacher was with the children over the
 *  days that were watched, and the days the room was alone. Null with no
 *  watched day: never a made-up 100 %. */
export function historyStats(days: RoomDay[]) {
  const watched = days.filter((d) => d.supervised !== null);
  const pct = watched.length === 0
    ? null
    : watched.reduce((n, d) => n + (d.supervised as number), 0) / watched.length;
  const aloneDays = days.filter((d) => d.aloneSeconds > 0);
  return {
    pct,
    watchedDays: watched.length,
    aloneDays: aloneDays.length,
    aloneMinutes: Math.round(days.reduce((n, d) => n + d.aloneSeconds, 0) / 60),
  };
}

/* ---------- event log ---------- */

/** One change of state in the room's event log. */
export interface LogRow {
  key: string;
  at: { utc: string; tzOffsetMinutes: number };
  state: RoomState;
  /** How long it lasted; null while it is still going. */
  seconds: number | null;
}

/** The log is the room's recorded segments, newest first: one row where a
 *  state began. It holds only what the engine recorded - no names, and no
 *  event the engine did not write down. */
export function logRows(segments: RoomSegment[]): LogRow[] {
  return segments
    .map((s) => {
      const a = Date.parse(s.start.utc);
      const b = s.end ? Date.parse(s.end.utc) : NaN;
      return {
        key: `${s.start.utc}:${s.state}`,
        at: s.start,
        state: s.state,
        seconds: Number.isFinite(a) && Number.isFinite(b) ? Math.max(0, (b - a) / 1000) : null,
        ms: a,
      };
    })
    .sort((x, y) => y.ms - x.ms)
    .map(({ ms: _ms, ...row }) => row);
}
