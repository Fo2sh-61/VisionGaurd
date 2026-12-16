import type { Translate } from '@/app/LanguageContext';
import { kindLabel, secondsText } from '@/app/incidentsView';
import { pctNumber } from '@/app/insightsView';
import type { Language, MessageKey } from '@/i18n';
import { formatCount, formatList, formatShortDate } from '@/services/format';
import type {
  Comment, Instant, ReportBase, ReportMeasure, ReportSource, RoomSegment, RoomState,
  StaffDayStatus,
} from '@/services/wire';
import type { IncidentKind } from '@/services/wire';

/** What the report reader says and decides, once (spec 038, slice 5). Pure
 *  functions and strings, no markup. The engine sends numbers, keys and reasons
 *  (`contracts/insights-api.md`); every sentence is built here. A comment with
 *  a key this file does not know, or one whose input is missing, is simply
 *  absent: never a raw key, never an invented number. No sentence states a
 *  cause. */

/* ---------- comments ---------- */

const KEY: Record<string, MessageKey> = {
  'day.good': 'v2.report.c.day.good',
  'day.attention': 'v2.report.c.day.attention',
  'day.attendance': 'v2.report.c.day.attendance',
  'day.allPickupsListed': 'v2.report.c.day.allPickupsListed',
  'day.supervision': 'v2.report.c.day.supervision',
  'day.cantConfirmRoom': 'v2.report.c.day.cantConfirmRoom',
  'day.aloneRoom': 'v2.report.c.day.aloneRoom',
  'day.alerts': 'v2.report.c.day.alertsAll',
  'week.supervision': 'v2.report.c.week.supervision',
  'week.targets': 'v2.report.c.week.targets',
  'week.aloneTotal': 'v2.report.c.week.aloneTotal',
  'week.pickups': 'v2.report.c.week.pickups',
  'week.staff': 'v2.report.c.week.staff',
  'm.alone.sub': 'v2.report.c.m.alone.many',
  'm.staff.sub': 'v2.report.c.m.staff.sub',
  'm.pickups.sub': 'v2.report.c.m.pickups.sub',
  'well.supervisionMet': 'v2.report.c.well.supervisionMet',
  'well.roomsCovered': 'v2.report.c.well.roomsCovered',
  'well.noAlone': 'v2.report.c.well.noAlone',
  'well.allAnswered': 'v2.report.c.well.allAnswered',
  'well.noWrongAdult': 'v2.report.c.well.noWrongAdult',
  'well.staffUp': 'v2.report.c.well.staffUp',
  'well.attendance': 'v2.report.c.well.attendance',
  'attn.wrongAdult': 'v2.report.c.attn.wrongAdult',
  'attn.aloneTotal': 'v2.report.c.attn.aloneTotal',
  'attn.aloneWindow': 'v2.report.c.attn.aloneWindow',
  'attn.aloneRoom': 'v2.report.c.attn.aloneRoom',
  'attn.slowAnswer': 'v2.report.c.attn.slowAnswer',
  'attn.cantConfirm': 'v2.report.c.attn.cantConfirm',
  'attn.ratio': 'v2.report.c.attn.ratio',
  'attn.staffLate': 'v2.report.c.attn.staffLate',
  'attn.staffAbsent': 'v2.report.c.attn.staffAbsent',
  'attn.latePickups': 'v2.report.c.attn.latePickups',
  'attn.permissionEnded': 'v2.report.c.attn.permissionEnded',
  'attn.cameraOutage': 'v2.report.c.attn.cameraOutage',
  'fu.checkCameraRoom': 'v2.report.c.fu.checkCameraRoom',
  'fu.lookAtRoom': 'v2.report.c.fu.lookAtRoom',
  'fu.reviewPermission': 'v2.report.c.fu.reviewPermission',
  'fu.fixCamera': 'v2.report.c.fu.fixCamera',
  'fu.checkPickups': 'v2.report.c.fu.checkPickups',
  'fu.openAlerts': 'v2.report.c.fu.openAlerts',
  'fu.staffAbsence': 'v2.report.c.fu.staffAbsence',
};

/** Params that are counts or percentages: formatted for the reader's digits. */
const NUMBER_PARAMS = new Set([
  'n', 'min', 'totalMin', 'pct', 'sharePct', 'usualPct', 'beforePct', 'total', 'open',
  'answered', 'came', 'enrolled', 'home', 'late', 'wrong', 'met', 'of', 'beforeMet',
  'onTime', 'expected', 'lateMin', 'target', 'limit',
]);
const SECOND_PARAMS = new Set(['avgSec', 'sec']);
const SECOND_NAME: Record<string, string> = { avgSec: 'avg', sec: 'sec' };

const num = (v: string | number | undefined): number | null => {
  if (v === undefined || v === '') return null;
  const n = typeof v === 'number' ? v : Number(v);
  return Number.isFinite(n) ? n : null;
};

/** One sentence for one comment, or `null` when there is nothing true to say.
 *  `extra` carries numbers the report knows and the comment does not repeat
 *  (the weekly alone limit, the supervision target). */
export function reportComment(
  t: Translate, language: Language, comment: Comment | null | undefined,
  extra: Record<string, string | number> = {},
): string | null {
  if (!comment) return null;
  const p = { ...extra, ...(comment.params ?? {}) };
  let key = KEY[comment.key];
  if (!key) return null;

  // The variants of one rule: the same key, a different sentence.
  switch (comment.key) {
    case 'day.supervision': {
      const diff = num(p.diffPts);
      if (num(p.usualPct) !== null && diff !== null) {
        key = diff < 0 ? 'v2.report.c.day.supervisionBelow'
          : diff > 0 ? 'v2.report.c.day.supervisionAbove' : 'v2.report.c.day.supervisionSame';
      }
      break;
    }
    case 'day.attention':
      if (num(p.n) === 1) key = 'v2.report.c.day.attentionOne';
      break;
    case 'day.aloneRoom':
      if (num(p.n) === 1) key = 'v2.report.c.day.aloneRoomOne';
      break;
    case 'day.alerts': {
      const open = num(p.open);
      if (open === null) return null;
      const avg = num(p.avgSec) !== null;
      key = open > 0
        ? (avg ? 'v2.report.c.day.alertsOpen' : 'v2.report.c.day.alertsOpenNoAvg')
        : (avg ? 'v2.report.c.day.alertsAll' : 'v2.report.c.day.alertsAllNoAvg');
      break;
    }
    case 'week.supervision': {
      const diff = num(p.diffPts);
      if (num(p.beforePct) !== null && diff !== null) {
        key = diff > 0 ? 'v2.report.c.week.supervisionUp'
          : diff < 0 ? 'v2.report.c.week.supervisionDown' : 'v2.report.c.week.supervisionSame';
      }
      break;
    }
    case 'week.pickups':
      // Late pickups are not always observable: the sentence then leaves them out.
      if (p.late === undefined) key = 'v2.report.c.week.pickupsNoLate';
      break;
    case 'week.targets':
      if (num(p.beforeMet) !== null) key = 'v2.report.c.week.targetsBefore';
      break;
    case 'week.aloneTotal':
      if (num(p.n) === 1) key = 'v2.report.c.week.aloneTotalOne';
      break;
    case 'week.staff':
      if (num(p.beforePct) !== null) key = 'v2.report.c.week.staffBefore';
      break;
    case 'm.alone.sub': {
      const n = num(p.n);
      if (n === null) return null;
      const room = typeof p.room === 'string' && p.room !== '';
      const times = typeof p.times === 'string' && p.times.trim() !== '';
      key = n === 0 ? 'v2.report.c.m.alone.none'
        : !room ? 'v2.report.c.m.alone.many'
          : n === 1 ? (times ? 'v2.report.c.m.alone.one' : 'v2.report.c.m.alone.oneNoTimes')
            : (times ? 'v2.report.c.m.alone.room' : 'v2.report.c.m.alone.roomNoTimes');
      break;
    }
    case 'm.staff.sub':
      if (p.lateName !== undefined && num(p.lateMin) !== null) key = 'v2.report.c.m.staff.late';
      break;
    case 'm.pickups.sub':
      if (p.lateAt !== undefined) key = 'v2.report.c.m.pickups.lateAt';
      else if (p.late === undefined) key = 'v2.report.c.m.pickups.noLate';
      break;
    default:
  }

  const args: Record<string, string | number> = {};
  for (const [name, value] of Object.entries(p)) {
    if (SECOND_PARAMS.has(name)) {
      const s = num(value);
      if (s === null) return null;
      args[SECOND_NAME[name]] = secondsText(t, language, s);
    } else if (name === 'diffPts') {
      const d = num(value);
      if (d === null) return null;
      args[name] = formatCount(Math.abs(d), language);
    } else if (NUMBER_PARAMS.has(name)) {
      const n = num(value);
      if (n === null) return null;
      args[name] = formatCount(n, language);
    } else if (name === 'day') {
      args[name] = formatShortDate(String(value), language);
    } else if (name === 'kind') {
      args[name] = kindLabel(t, String(value) as IncidentKind);
    } else if (name === 'times' || name === 'rooms') {
      const list = String(value).split(',').map((s) => s.trim()).filter(Boolean);
      args[name] = formatList(list, language);
    } else {
      args[name] = String(value);
    }
  }
  return t(key, args);
}

/** The lines of a list of comments, the unknown ones dropped. */
export function reportLines(
  t: Translate, language: Language, comments: Comment[] | null | undefined,
  extra: Record<string, string | number> = {},
): string[] {
  return (comments ?? [])
    .map((c) => reportComment(t, language, c, extra))
    .filter((s): s is string => s !== null);
}

/* ---------- the five measures ---------- */

export interface MeasureView {
  key: ReportMeasure['key'];
  label: string;
  /** The big number, or "No data" / "—". */
  number: string;
  sub: string | null;
  chip: { tone: 'good' | 'bad' | 'neutral'; text: string } | null;
  target: { text: string; met: boolean | null } | null;
  /** Why there is no figure, when the block is off. */
  off: boolean;
}

const LABEL: Record<ReportMeasure['key'], MessageKey> = {
  supervision: 'v2.report.m.supervision',
  alone: 'v2.report.m.alone',
  staffOnTime: 'v2.report.m.staffOnTime',
  pickups: 'v2.report.m.pickups',
  unknownAdults: 'v2.report.m.unknownAdults',
};

/** Whole minutes for a minutes `Measure`, "No data" for none. */
function minutesNumber(t: Translate, language: Language, v: number | null): string {
  return v === null ? t('v2.report.noData') : t('v2.report.minutes', { n: formatCount(Math.round(v), language) });
}

/** One measure's figure as text: a percentage, minutes or a count; "No data"
 *  for none, and "—" for the measure that is switched off. */
export function valueText(
  t: Translate, language: Language, key: ReportMeasure['key'], value: number | null,
  missedTarget?: number | null,
): string {
  if (key === 'unknownAdults') return t('v2.report.dash');
  if (value === null) return t('v2.report.noData');
  if (key === 'alone') return minutesNumber(t, language, value);
  if (key === 'pickups') return formatCount(Math.round(value), language);
  return `${formatCount(pctNumber(value, missedTarget), language)}%`;
}

export function measureView(
  t: Translate, language: Language, report: ReportBase, m: ReportMeasure,
): MeasureView {
  const daily = report.kind === 'daily';
  const ref = t(daily ? 'v2.report.m.refDay' : 'v2.report.m.refWeek');
  const value = m.value.value;
  const off = m.state !== 'live';

  const number = off ? (m.key === 'unknownAdults' ? t('v2.report.dash') : t('v2.report.noData'))
    : valueText(t, language, m.key, value, m.target && m.target.met === false ? m.target.value : null);

  let chip: MeasureView['chip'] = null;
  if (!off && m.key !== 'unknownAdults' && value !== null) {
    const u = m.usual;
    if (u.state === 'noEarlier' || u.diff === null) {
      chip = { tone: 'neutral', text: t('v2.report.m.usualNone') };
    } else if (m.key === 'alone') {
      // Under a minute the difference keeps one decimal, so "0 min" is never
      // shown beside an arrow that says it moved.
      const d = Math.abs(u.diff);
      const n = formatCount(d < 1 ? Math.round(d * 10) / 10 : Math.round(d), language);
      chip = u.state === 'usual'
        ? { tone: 'neutral', text: t('v2.report.m.usualSame', { ref }) }
        : u.state === 'better'
          ? { tone: 'good', text: t('v2.report.m.minBetter', { n, ref }) }
          : { tone: 'bad', text: t('v2.report.m.minWorse', { n, ref }) };
    } else if (m.key === 'pickups') {
      const n = formatCount(Math.round(Math.abs(u.diff)), language);
      chip = u.state === 'higher' ? { tone: 'neutral', text: t('v2.report.m.higher', { n, ref }) }
        : u.state === 'lower' ? { tone: 'neutral', text: t('v2.report.m.lower', { n, ref }) }
          : { tone: 'neutral', text: t('v2.report.m.usualSame', { ref }) };
    } else {
      const n = formatCount(Math.round(Math.abs(u.diff) * 1000) / 10, language);
      chip = u.state === 'better' ? { tone: 'good', text: t('v2.report.m.usualBetter', { n, ref }) }
        : u.state === 'worse' ? { tone: 'bad', text: t('v2.report.m.usualWorse', { n, ref }) }
          : { tone: 'neutral', text: t('v2.report.m.usualSame', { ref }) };
    }
  }

  let target: MeasureView['target'] = null;
  if (m.target && m.key !== 'unknownAdults') {
    const v = m.target.value;
    const text = m.key === 'alone'
      ? t('v2.report.m.targetAtMost', { n: formatCount(v, language) })
      : m.key === 'pickups'
        ? t('v2.report.m.targetLate', { n: formatCount(v, language) })
        : t('v2.report.m.targetAtLeast', { n: formatCount(Math.round(v * 1000) / 10, language) });
    target = { text, met: m.target.met };
  }

  return {
    key: m.key,
    label: t(LABEL[m.key]),
    number,
    sub: m.key === 'supervision' ? (off ? null : t('v2.report.m.supervisionSub'))
      : reportComment(t, language, m.sub),
    chip,
    target,
    off,
  };
}

/** The footer's "built from ...": only the sources that were running. */
export function sourcesText(t: Translate, language: Language, sources: ReportSource[]): string | null {
  const key: Record<ReportSource, MessageKey> = {
    rooms: 'v2.report.srcRooms', staff: 'v2.report.srcStaff',
    arrival: 'v2.report.srcArrival', pickup: 'v2.report.srcPickup',
  };
  const names = sources.map((s) => t(key[s]));
  return names.length ? formatList(names, language) : null;
}

/* ---------- time and dates ---------- */

const pad2 = (n: number): string => String(n).padStart(2, '0');

/** "HH:MM" on the site's clock from an instant. */
export function hhmm(at: Instant | null | undefined): string | null {
  if (!at) return null;
  const d = new Date(Date.parse(at.utc) + at.tzOffsetMinutes * 60_000);
  if (Number.isNaN(d.getTime())) return null;
  return `${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}`;
}

/** Hours on site, "7:05", from seconds; null stays null. */
export function hoursText(language: Language, seconds: number | null): string | null {
  if (seconds === null) return null;
  const m = Math.round(seconds / 60);
  const h = Math.floor(m / 60);
  const r = m % 60;
  return `${formatCount(h, language)}:${r < 10 ? formatCount(0, language) : ''}${formatCount(r, language)}`;
}

/** Adds days to a "YYYY-MM-DD". */
export function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Today on the site's clock, from an instant the engine stamped. */
export function siteDate(at: Instant): string {
  return new Date(Date.parse(at.utc) + at.tzOffsetMinutes * 60_000).toISOString().slice(0, 10);
}

/* ---------- the day at a glance ---------- */

export type BarState = RoomState;
export interface Bar { state: BarState; left: number; width: number }

/** Segments as fractions of the nursery day. A gap is not drawn: the track
 *  behind is hatched, because time the engine did not record is not "fine". */
export function timelineBars(
  segments: RoomSegment[], from: Instant, to: Instant,
): Bar[] {
  const a = Date.parse(from.utc);
  const b = Date.parse(to.utc);
  if (!Number.isFinite(a) || !Number.isFinite(b) || b <= a) return [];
  const total = b - a;
  const bars: Bar[] = [];
  for (const s of segments) {
    const start = Math.max(Date.parse(s.start.utc), a);
    const end = Math.min(s.end ? Date.parse(s.end.utc) : b, b);
    if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) continue;
    bars.push({ state: s.state, left: (start - a) / total, width: (end - start) / total });
  }
  return bars;
}

/** Tick labels along the day: whole hours, no more than seven. */
export function dayTicks(from: Instant, to: Instant): { at: number; label: string }[] {
  const a = Date.parse(from.utc);
  const b = Date.parse(to.utc);
  if (!Number.isFinite(a) || !Number.isFinite(b) || b <= a) return [];
  const off = from.tzOffsetMinutes * 60_000;
  const first = Math.ceil((a + off) / 3_600_000) * 3_600_000 - off;
  const hours: number[] = [];
  for (let x = first; x < b; x += 3_600_000) hours.push(x);
  const step = Math.max(1, Math.ceil(hours.length / 7));
  return hours.filter((_, i) => i % step === 0).map((x) => ({
    at: (x - a) / (b - a),
    label: hhmm({ utc: new Date(x).toISOString(), tzOffsetMinutes: from.tzOffsetMinutes }) ?? '',
  }));
}

/* ---------- chunks, for sheets that grow ---------- */

/** Splits rows over sheets: `first` on the first, `next` on each after. An
 *  empty list is one empty chunk, so the section still draws its heading. */
export function chunkRows<T>(rows: T[], first: number, next: number): T[][] {
  if (rows.length <= first) return [rows];
  const out: T[][] = [rows.slice(0, first)];
  for (let i = first; i < rows.length; i += next) out.push(rows.slice(i, i + next));
  return out;
}

/* ---------- small words ---------- */

export const staffChipKey: Record<StaffDayStatus, MessageKey> = {
  onTime: 'v2.report.c.onTime',
  late: 'v2.report.c.lateShort',
  absent: 'v2.report.c.absent',
  excused: 'v2.report.c.excused',
  notRecorded: 'v2.report.c.notRecorded',
};

/** "2 min" style text for a count of minutes; null stays "No data". */
export function minText(t: Translate, language: Language, minutes: number | null): string {
  return minutes === null ? t('v2.report.noData')
    : t('v2.report.minutes', { n: formatCount(Math.round(minutes), language) });
}

/** The reader's address for a report. */
export const dailyLink = (date: string): string => `/report/daily?date=${date}`;
export const weeklyLink = (from: string): string => `/report/weekly?from=${from}`;

/* ---------- pickups ---------- */

const WHY: Record<string, MessageKey> = {
  permissionEnded: 'v2.pickup.whyPermissionEnded',
  notLinked: 'v2.pickup.whyNotLinked',
  noAdult: 'v2.pickup.whyNoAdult',
  twoAdults: 'v2.pickup.whyTwoAdults',
  unknownFace: 'v2.pickup.whyUnknownFace',
  lowScore: 'v2.pickup.whyLowScore',
};

/** Why a pickup row is not plainly authorised, from the stored code and date.
 *  An unknown code is shown as nothing, never as the raw code. */
export function pickupWhy(
  t: Translate, language: Language, reason: string | null, date: string | null,
): string {
  const key = reason ? WHY[reason] : undefined;
  if (!key) return '';
  return t(key, { d: date ? formatShortDate(date, language) : '' });
}
