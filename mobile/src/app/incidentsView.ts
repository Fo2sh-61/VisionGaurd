import type { Translate } from '@/app/LanguageContext';
import type { Language, MessageKey } from '@/i18n';
import { formatCount, formatEventTime, formatShortDate } from '@/services/format';
import type {
  Incident, IncidentKind, IncidentList, IncidentStatus, IncidentTiles, Instant,
} from '@/services/wire';
import type { Tone } from '@/types';

/** What the Incidents page decides and says, once (spec 038, slice 4). Pure
 *  functions and strings, no markup, no React: the console and the phone hold
 *  this file byte-for-byte (`tools/check_parity.py`).
 *
 *  Rules that keep it honest (AGENTS.md): the engine sends codes, times and
 *  counts and every sentence is built here (rule 4); "Average response" is a
 *  real mean or "No data yet", never 0; a moment still going has no length
 *  made up for it; an incident names a place, never a child. */

/** The kind chips, in the design's order, then the roll call. There is no
 *  chip for an unknown adult: that source is switched off until the owner's
 *  adult-or-child model exists. */
export const CHIP_KINDS: IncidentKind[] = [
  'alone', 'unconfirmed', 'ratio', 'danger', 'notAuthorised', 'notSure', 'camera', 'rollCall',
];

const KIND_KEY: Record<IncidentKind, MessageKey> = {
  alone: 'v2.incidents.kindAlone',
  unconfirmed: 'v2.incidents.kindUnconfirmed',
  ratio: 'v2.incidents.kindRatio',
  danger: 'v2.incidents.kindDanger',
  camera: 'v2.incidents.kindCamera',
  notAuthorised: 'v2.incidents.kindNotAuthorised',
  notSure: 'v2.incidents.kindNotSure',
  unknownAdult: 'v2.incidents.kindUnknownAdult',
  rollCall: 'v2.incidents.kindRollCall',
};

export const kindLabel = (t: Translate, kind: IncidentKind): string => t(KIND_KEY[kind]);

/** Red where a child may be at risk, amber where a person should look, grey for
 *  a camera that is off. */
export const kindTone = (kind: IncidentKind): Tone =>
  kind === 'alone' || kind === 'danger' || kind === 'notAuthorised' || kind === 'rollCall' ? 'bad'
    : kind === 'camera' ? 'neutral'
      : 'warn';

/** One line-drawn glyph per kind, on a 24 box. Drawn here, not copied from the
 *  design's sample set. */
export const KIND_ICON: Record<IncidentKind, string> = {
  alone: 'M12 5a3 3 0 1 0 0 6 3 3 0 0 0 0-6 M6 19c0-3.3 2.7-6 6-6s6 2.7 6 6',
  unconfirmed: 'M9.5 9a2.5 2.5 0 1 1 4 2c-1 .8-1.5 1.2-1.5 2.5 M12 17v.5',
  ratio: 'M8 11a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5 M3 19c0-2.8 2.2-5 5-5s5 2.2 5 5 M17 10a2 2 0 1 0 0-4 M15.5 14.2c2.4 0 4.5 1.9 4.5 4.8',
  danger: 'M12 4 L21 19 H3 Z M12 10v4 M12 16.5v.5',
  camera: 'M4 8h11v8H4z M15 11l5-3v8l-5-3',
  notAuthorised: 'M12 4l7 3v5c0 4-3 7-7 8-4-1-7-4-7-8V7z M9 9l6 6',
  notSure: 'M12 4l7 3v5c0 4-3 7-7 8-4-1-7-4-7-8V7z M12 9.5v3 M12 15v.5',
  unknownAdult: 'M12 5a3 3 0 1 0 0 6 3 3 0 0 0 0-6 M6 19c0-3.3 2.7-6 6-6s6 2.7 6 6',
  rollCall: 'M7 4h10v16H7z M10 9h4 M10 13h4',
};

export const statusTone = (status: IncidentStatus): Tone =>
  status === 'open' ? 'bad' : status === 'acknowledged' ? 'warn' : 'good';

/** Only an open incident can be acknowledged. A roll call is closed by ending
 *  it, never by an acknowledgement, so it never offers the button. */
export const canAcknowledge = (incident: Incident): boolean =>
  incident.status === 'open' && incident.kind !== 'rollCall';

/** First word of a name: the chip is narrow. The panel gives the whole name. */
export const firstName = (name: string): string => name.trim().split(/\s+/)[0] || name;

/* ---------- time ---------- */

/** "40 s" under a minute, else "3 min" (rounded), else "1 h 05 min". */
export function secondsText(t: Translate, language: Language, seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return t('v2.incidents.sec', { n: formatCount(s, language) });
  if (s < 3600) return t('v2.incidents.min', { n: formatCount(Math.round(s / 60), language) });
  return t('v2.incidents.hourMin', {
    h: formatCount(Math.floor(s / 3600), language),
    m: formatCount(Math.round((s % 3600) / 60), language).padStart(2, '0'),
  });
}

const ms = (at: Instant): number => Date.parse(at.utc);

/** How long it lasted, in seconds: null while it is still going, and null for
 *  a moment with no length (a pickup row ends when it is raised). */
export function lengthSeconds(incident: Incident): number | null {
  if (!incident.endedAt) return null;
  const s = (ms(incident.endedAt) - ms(incident.raisedAt)) / 1000;
  return Number.isFinite(s) && s >= 1 ? s : null;
}

/** "Today, 3:19 pm · 45 s". A moment still going says "still going", not a
 *  length counted from this computer's clock. */
export function whenText(t: Translate, language: Language, incident: Incident): string {
  const when = formatEventTime(incident.raisedAt, language);
  const s = lengthSeconds(incident);
  const len = !incident.endedAt ? t('v2.incidents.stillGoing') : s === null ? '' : secondsText(t, language, s);
  return len ? t('v2.incidents.whenLength', { when, len }) : when;
}

/* ---------- status ---------- */

/** The chip in the table (first name) or the panel (whole name). */
export function statusText(
  t: Translate, language: Language, incident: Incident, whole = false,
): string {
  const ack = incident.acknowledged;
  if (incident.status === 'open' || !ack) return t('v2.incidents.statusOpen');
  // A roll call is ended, not answered: no response time is read into it.
  if (incident.kind === 'rollCall') {
    return t('v2.incidents.statusRollEnded', { who: whole ? ack.by : firstName(ack.by) });
  }
  const args = {
    who: whole ? ack.by : firstName(ack.by),
    time: secondsText(t, language, ack.seconds),
  };
  return t(incident.status === 'resolved' ? 'v2.incidents.statusResolved' : 'v2.incidents.statusAck', args);
}

/* ---------- tiles ---------- */

/** The mean response, or "No data yet" when nothing was acknowledged. */
export function averageText(t: Translate, language: Language, tiles: IncidentTiles | null): string {
  if (!tiles || tiles.averageResponseSeconds === null || tiles.answered <= 0) {
    return t('v2.incidents.averageNone');
  }
  return secondsText(t, language, tiles.averageResponseSeconds);
}

export const countKind = (items: Incident[], kind: IncidentKind): number =>
  items.filter((i) => i.kind === kind).length;

export const countOpen = (items: Incident[]): number =>
  items.filter((i) => i.status === 'open').length;

/* ---------- filters ---------- */

export interface IncidentFilter {
  kind: IncidentKind | 'all';
  openOnly: boolean;
  /** A `placeKey`, or '' for every place. */
  place: string;
  query: string;
}

/** The place in words. A roll call on a site with no name set reads "Whole
 *  site", never an empty place after a dot. */
export const placeLabel = (t: Translate, i: Incident): string =>
  i.placeName.trim() || t('v2.incidents.wholeSite');

export const placeKey = (i: Incident): string => `${i.placeKind}:${i.placeId ?? i.placeName}`;

/** The places that appear in the list, once each, sorted by name. */
export function placeOptions(items: Incident[], t: Translate): { key: string; name: string }[] {
  const seen = new Map<string, string>();
  for (const i of items) if (!seen.has(placeKey(i))) seen.set(placeKey(i), placeLabel(t, i));
  return Array.from(seen, ([key, name]) => ({ key, name }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

/** The kind word and the place, nothing else: a note is not searched. */
export function filterIncidents(t: Translate, items: Incident[], f: IncidentFilter): Incident[] {
  const needle = f.query.trim().toLowerCase();
  return items.filter((i) => {
    if (f.kind !== 'all' && i.kind !== f.kind) return false;
    if (f.openOnly && i.status !== 'open') return false;
    if (f.place && placeKey(i) !== f.place) return false;
    if (!needle) return true;
    return `${kindLabel(t, i.kind)} ${i.placeName}`.toLowerCase().includes(needle);
  });
}

/** The response time of one row: 0 for one nobody acknowledged, and for a roll
 *  call, whose length is how long it ran, not how fast anyone answered. */
const responseSeconds = (i: Incident): number =>
  i.kind === 'rollCall' ? 0 : i.acknowledged?.seconds ?? 0;

/** Slowest response first; one nobody acknowledged counts as 0 so it falls to
 *  the end. The engine's own order (newest first) breaks ties. */
export function slowestFirst(items: Incident[]): Incident[] {
  return items
    .map((i, n) => ({ i, n }))
    .sort((a, b) => responseSeconds(b.i) - responseSeconds(a.i) || a.n - b.n)
    .map((x) => x.i);
}

/* ---------- the period ---------- */

export type Period = 'today' | 'week' | 'month';

const pad = (n: number): string => String(n).padStart(2, '0');

function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
}

/** The dates a Manager's period asks for, from the site's own today: the last
 *  7 days with today, or this calendar month so far. Today asks for none (the
 *  engine answers for its own today). `null` while the site's date is unknown. */
export function periodRange(period: Period, today: string): { from: string; to: string } | undefined | null {
  if (period === 'today') return undefined;
  if (!today) return null;
  return period === 'week'
    ? { from: addDays(today, -6), to: today }
    : { from: `${today.slice(0, 8)}01`, to: today };
}

/** "Today, Wed 16 Dec" or "Wed 10 Dec – Wed 16 Dec", from the dates the engine
 *  answered for. */
export function coverText(t: Translate, language: Language, list: IncidentList | null): string {
  if (!list || !list.fromDate || !list.toDate) return '';
  const a = formatShortDate(list.fromDate, language);
  if (list.fromDate === list.toDate) return t('v2.incidents.coverToday', { d: a });
  return t('v2.incidents.coverRange', { a, b: formatShortDate(list.toDate, language) });
}
