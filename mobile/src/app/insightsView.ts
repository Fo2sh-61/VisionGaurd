import type { Translate } from '@/app/LanguageContext';
import { kindLabel, secondsText } from '@/app/incidentsView';
import type { Language, MessageKey } from '@/i18n';
import { formatCount, formatList, formatShortDate } from '@/services/format';
import type {
  BlockReason, BlockState, Comment, CommentParams, Insights, InsightsPeriod, IncidentKind,
  Measure, ReportMeasure, Usual,
} from '@/services/wire';

/** What the Insights page decides and says, once (spec 038, slice 5). Pure
 *  functions and strings, no markup, no React: the console and the phone hold
 *  this file byte-for-byte (`tools/check_parity.py`).
 *
 *  Rules that keep it honest (AGENTS.md): the engine sends numbers, keys and
 *  reasons and every sentence is built here (rule 4); a figure with no data is
 *  "No data", never 0, and a measured 0 stays 0; a comment the engine did not
 *  send, or one whose key this file does not know, is simply absent (never a
 *  raw key on the screen); nothing here states a cause. */

/** The share of a room's minutes over its ratio that the engine calls "bad"
 *  (`RATIO_BAD`); only used to word `ratio.fine`. */
export const RATIO_BAD_PCT = 10;

/* ---------- block states and reasons ---------- */

const REASON_KEY: Record<BlockReason, MessageKey> = {
  roomsOff: 'v2.insights.reason.roomsOff',
  noRooms: 'v2.insights.reason.noRooms',
  restDay: 'v2.insights.reason.restDay',
  notEnoughRecorded: 'v2.insights.reason.notEnoughRecorded',
  samplesNotStarted: 'v2.insights.reason.samplesNotStarted',
  recognitionOff: 'v2.insights.reason.recognitionOff',
  noArrivalDoor: 'v2.insights.reason.noArrivalDoor',
  noPickupDoor: 'v2.insights.reason.noPickupDoor',
  noArrivalsRecorded: 'v2.insights.reason.noArrivalsRecorded',
  alertsOff: 'v2.insights.reason.alertsOff',
  zonesOff: 'v2.insights.reason.zonesOff',
  unknownAdultOff: 'v2.insights.reason.unknownAdultOff',
  pickupWindowEndsEarly: 'v2.insights.reason.pickupWindowEndsEarly',
  timesheetCapped: 'v2.insights.reason.timesheetCapped',
};

/** Why a block has nothing to draw, in words. `null` when the engine named no
 *  reason (the caller then says plain "No data yet"). */
export function reasonText(
  t: Translate,
  reason: BlockReason | null,
  params: CommentParams | null,
  language?: Language,
): string | null {
  if (!reason) return null;
  // Counting has begun but this period predates it: the date is the useful part.
  if (reason === 'samplesNotStarted' && params && typeof params.since === 'string') {
    return t('v2.insights.reason.samplesSince', {
      since: language ? formatShortDate(params.since, language) : params.since,
    });
  }
  const args: Record<string, string | number> = {};
  for (const [k, v] of Object.entries(params ?? {})) args[k] = v;
  return t(REASON_KEY[reason], args);
}

/** A block draws its figures only when it is live. */
export const isLive = (state: BlockState): boolean => state === 'live';

/* ---------- numbers ---------- */

/** "98.4%" from a 0..1 fraction; "No data" for none. A real 0 reads "0%". */
export function pctText(
  t: Translate, language: Language, fraction: number | null, missedTarget?: number | null,
): string {
  if (fraction === null || !Number.isFinite(fraction)) return t('v2.insights.noData');
  return `${formatCount(pctNumber(fraction, missedTarget), language)}%`;
}

/** The percentage a figure shows. One decimal as a rule; when the target was
 *  missed (`missedTarget`, a 0..1 fraction) but one decimal would read as the
 *  target itself (97.96 shown as 98.0), two decimals cut down, so the figure
 *  and "missed" cannot disagree. */
export function pctNumber(fraction: number, missedTarget?: number | null): number {
  const f = Math.min(1, Math.max(0, fraction));
  const v = Math.round(f * 1000) / 10;
  if (missedTarget !== null && missedTarget !== undefined && f < missedTarget
    && v >= Math.round(missedTarget * 1000) / 10) {
    return Math.floor(f * 10000) / 100;
  }
  return v;
}

/** Whole minutes from seconds, rounded once (half up); null stays null. */
export const minutesFromSeconds = (seconds: number | null): number | null =>
  seconds === null ? null : Math.floor(seconds / 60 + 0.5);

/** A 0..1 fraction as the ring's `stroke-dasharray` ("p 100-p"). */
export function ringDash(fraction: number | null): string {
  const p = fraction === null ? 0 : Math.round(Math.min(1, Math.max(0, fraction)) * 1000) / 10;
  return `${p} ${Math.round((100 - p) * 10) / 10}`;
}

export type SupTone = 'good' | 'ok' | 'low' | 'none';

/** The one colour scale for a room (Insights and the reports): at or above
 *  `good` is green, at or above `low` is light, below is amber. */
export function supTone(
  fraction: number | null, good: number, low: number,
): SupTone {
  if (fraction === null) return 'none';
  return fraction >= good ? 'good' : fraction >= low ? 'ok' : 'low';
}

/** Height of one tiny day bar, as a percentage: the design's 90..100 % window,
 *  never below 6 so a bar is always seen. `null` has no bar (it is hatched). */
export function supBarHeight(fraction: number | null): number {
  if (fraction === null) return 100;
  return Math.max(6, (fraction * 100 - 90) * 10);
}

/** How dark a heat cell is: a share (25..100) of the colour. 0 minutes is not
 *  shaded at all, and `null` (not measured) is hatched by the caller. */
export function cellShade(minutes: number | null, max: number): number {
  if (minutes === null || minutes <= 0 || max <= 0) return 0;
  return Math.round(25 + (75 * Math.min(minutes, max)) / max);
}

/** The largest cell, so the shades are relative to this period. */
export function heatMax(rows: { minutes: (number | null)[] }[]): number {
  let max = 0;
  for (const r of rows) for (const m of r.minutes) if (m !== null && m > max) max = m;
  return max;
}

/** A stacked day bar's total, over the kinds that are drawn. */
export const dayTotal = (byKind: Partial<Record<IncidentKind, number>>): number =>
  Object.values(byKind).reduce((s: number, n) => s + (n ?? 0), 0);

/* ---------- dates and the period ---------- */

const LOCALE = (language: Language): string => (language === 'ar' ? 'ar-EG' : 'en-GB');

/** "Sun 13" / "الأحد ١٣": the short column label of a day. */
export function dayShort(iso: string, language: Language): string {
  const d = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(LOCALE(language), {
    weekday: 'short', day: 'numeric', timeZone: 'UTC',
  }).format(d);
}

/** The header's period text, from the dates the engine answered for. */
export function periodText(t: Translate, language: Language, insights: Insights | null): string {
  if (!insights) return '';
  const a = formatShortDate(insights.fromDate, language);
  if (insights.period === 'today') {
    return t('v2.insights.coverToday', {
      d: a, from: insights.hoursFrom, to: insights.hoursTo,
    });
  }
  const b = formatShortDate(insights.toDate, language);
  const n = insights.days.length;
  if (n === 0) return t('v2.insights.coverRangeNone', { a, b });
  if (n === 1) return t('v2.insights.coverRangeOne', { a, b });
  return t('v2.insights.coverRange', { a, b, n: formatCount(n, language) });
}

const REF_KEY: Record<InsightsPeriod, MessageKey> = {
  today: 'v2.insights.vsToday',
  week: 'v2.insights.vsWeek',
  month: 'v2.insights.vsMonth',
};

export interface Chip {
  tone: 'good' | 'bad' | 'neutral';
  text: string;
}

/** "↑ 1.2 points vs last week" for a fraction measure. `usual` and `diff` are
 *  fractions, so the difference is shown in percentage points. With nothing
 *  earlier to compare with, the chip says so and claims no change. */
export function usualChip(
  t: Translate, language: Language, usual: Usual, period: InsightsPeriod,
): Chip {
  const ref = t(REF_KEY[period]);
  if (usual.state === 'noEarlier' || usual.diff === null) {
    return { tone: 'neutral', text: t('v2.insights.chipNoEarlier') };
  }
  const points = formatCount(Math.round(Math.abs(usual.diff) * 1000) / 10, language);
  if (usual.state === 'better') {
    return { tone: 'good', text: t('v2.insights.chipBetter', { n: points, ref }) };
  }
  if (usual.state === 'worse') {
    return { tone: 'bad', text: t('v2.insights.chipWorse', { n: points, ref }) };
  }
  return { tone: 'neutral', text: t('v2.insights.chipUsual', { ref }) };
}

/** The target line under a figure, with whether it was met. `null` when the
 *  period has no target for this measure (a month has no alone or late one). */
export function targetNote(
  t: Translate, language: Language, measure: ReportMeasure | undefined, kind: 'supervised' | 'alone' | 'staff' | 'late',
): { text: string; met: boolean | null } | null {
  const target = measure?.target;
  if (!measure || !target) return null;
  const n = kind === 'supervised' || kind === 'staff'
    ? formatCount(Math.round(target.value * 1000) / 10, language)
    : formatCount(target.value, language);
  const key: MessageKey = kind === 'supervised' ? 'v2.insights.targetSupervised'
    : kind === 'alone' ? 'v2.insights.targetAlone'
      : kind === 'staff' ? 'v2.insights.targetStaff' : 'v2.insights.targetLate';
  const base = t(key, { n });
  if (target.met === null) return { text: base, met: null };
  return {
    text: `${base} · ${t(target.met ? 'v2.insights.targetMet' : 'v2.insights.targetMissed')}`,
    met: target.met,
  };
}

export const measureOf = (insights: Insights, key: ReportMeasure['key']): ReportMeasure | undefined =>
  insights.measures.find((m) => m.key === key);

/** The figure of a `Measure`, or `null` when there is none. */
export const valueOf = (m: Measure | null | undefined): number | null => m?.value ?? null;

/* ---------- comments ---------- */

const COMMENT_KEY: Record<string, MessageKey> = {
  'supervision.cantConfirmMost': 'v2.insights.c.supervision.cantConfirmMost',
  'supervision.lowest': 'v2.insights.c.supervision.lowest',
  'supervision.allCovered': 'v2.insights.c.supervision.allCovered',
  'heat.episodesToday': 'v2.insights.c.heat.episodesToday',
  'heat.peakWindow': 'v2.insights.c.heat.peakWindow',
  'heat.noPattern': 'v2.insights.c.heat.noPattern',
  'heat.noneAlone': 'v2.insights.c.heat.noneAlone',
  'ratio.worst': 'v2.insights.c.ratio.worst',
  'ratio.fine': 'v2.insights.c.ratio.fine',
  'occupancy.fullest': 'v2.insights.c.occupancy.fullest',
  'alerts.summary': 'v2.insights.c.alerts.summary',
  'alerts.none': 'v2.insights.c.alerts.none',
  'response.summary': 'v2.insights.c.response.summary',
  'response.noneAnswered': 'v2.insights.c.response.noneAnswered',
  'staff.weakest': 'v2.insights.c.staff.weakest',
  'staff.allOnTime': 'v2.insights.c.staff.allOnTime',
  'rush.busiest': 'v2.insights.c.rush.busiest',
};

const num = (v: string | number | undefined): number | null => {
  if (v === undefined || v === '') return null;
  const n = typeof v === 'number' ? v : Number(v);
  return Number.isFinite(n) ? n : null;
};

/** Number-like params are formatted for the reader; times stay "HH:MM". */
const NUMBER_PARAMS = new Set([
  'n', 'min', 'totalMin', 'pct', 'sharePct', 'total', 'open', 'places', 'peak', 'answered',
  'target', 'late', 'avg', 'perDay',
]);
const SECOND_PARAMS: Record<string, string> = { avgSec: 'avg', slowestSec: 'slowest', sec: 'sec' };

/** One sentence for one comment the engine sent, or `null` when there is
 *  nothing true to say: an unknown key, or a missing input. */
export function commentText(
  t: Translate, language: Language, comment: Comment | null | undefined,
): string | null {
  if (!comment) return null;
  const params = comment.params ?? {};
  let key = COMMENT_KEY[comment.key];
  if (!key) return null;

  // The one-or-many and no-times variants of the same rule.
  if (comment.key === 'heat.episodesToday') {
    const n = num(params.n);
    const times = typeof params.times === 'string' ? params.times.trim() : '';
    if (n === null) return null;
    key = !times ? 'v2.insights.c.heat.episodesTodayNoTimes'
      : n === 1 ? 'v2.insights.c.heat.episodesTodayOne' : 'v2.insights.c.heat.episodesToday';
  }

  const args: Record<string, string | number> = {};
  for (const [name, value] of Object.entries(params)) {
    if (name in SECOND_PARAMS) {
      const s = num(value);
      if (s === null) return null;
      args[SECOND_PARAMS[name]] = secondsText(t, language, s);
    } else if (NUMBER_PARAMS.has(name)) {
      const n = num(value);
      if (n === null) return null;
      args[name] = formatCount(n, language);
    } else if (name === 'day') {
      args[name] = formatShortDate(String(value), language);
    } else if (name === 'kind') {
      args[name] = kindLabel(t, String(value) as IncidentKind);
    } else if (name === 'times') {
      const list = String(value).split(',').map((s) => s.trim()).filter(Boolean);
      args[name] = formatList(list, language);
    } else {
      args[name] = String(value);
    }
  }
  if (comment.key === 'ratio.fine') args.pct = formatCount(RATIO_BAD_PCT, language);
  return t(key, args);
}

/* ---------- where a click goes ---------- */

/** Incidents, narrowed by what the Insights card showed. Incidents reads
 *  `period`, `kind`, `room` and `sort` from the address. */
export function incidentsLink(opts: {
  period: InsightsPeriod; kind?: IncidentKind | 'all'; room?: string; sort?: 'slowest';
  /** The dates the Insights figure covers; the list opens on exactly these. */
  from?: string; to?: string;
}): string {
  const q = new URLSearchParams({ period: opts.period });
  if (opts.from && opts.to && opts.period !== 'today') {
    q.set('from', opts.from);
    q.set('to', opts.to);
  }
  if (opts.kind && opts.kind !== 'all') q.set('kind', opts.kind);
  if (opts.room) q.set('room', opts.room);
  if (opts.sort) q.set('sort', opts.sort);
  return `/incidents?${q.toString()}`;
}

export const roomLink = (roomId: string): string => `/rooms?room=${encodeURIComponent(roomId)}`;

/** The Pickup log shows one day at a time and takes no period: with a day it
 *  opens on that day, without one on today. */
export const pickupLink = (date?: string): string =>
  date ? `/pickup?date=${encodeURIComponent(date)}` : '/pickup';

/** The staff register on one day (Attendance reads `?date=`). */
export const attendanceLink = (date: string): string => `/attendance?date=${encodeURIComponent(date)}`;

/** The report the "Export PDF" button opens: the Daily report for Today (that
 *  day), the Weekly report for Week (the working week shown). A month has no
 *  report, so no address and no button. */
export function reportLink(insights: Insights | null): string | null {
  if (!insights) return null;
  if (insights.period === 'today') return `/report/daily?date=${insights.toDate}`;
  if (insights.period === 'week') return `/report/weekly?from=${insights.fromDate}`;
  return null;
}
