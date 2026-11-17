/** What was sent: the rules that decide what the delivery history says
 *  (spec 029, 030). Pure, no React, so the console and the phone read the
 *  same history the same way. The phone holds a byte copy.
 *
 *  Nothing here is counted from rows: "N left" is the engine's total minus
 *  what is shown, and the pill counts are the engine's own. Days are the
 *  SITE's calendar days, read from the offset on each instant; the browser's
 *  clock and time zone are never asked. */

import type { Language } from '@/i18n';
import type { Tone } from '@/types';
import type {
  DeliveryOutcome,
  DeliveryRecipientCount,
  DeliveryRow,
  Instant,
} from '@/services/wire';

export const PAGE = 20;
export const UNDO_MS = 8000;
/** The Settings card shows the latest few; the whole history is its own page. */
export const CARD_ROWS = 5;
export const OUTCOMES: readonly DeliveryOutcome[] = ['sent', 'failed', 'skipped', 'queued'];

const OUTCOME_TONE: Record<DeliveryOutcome, Tone> = {
  sent: 'good',
  failed: 'bad',
  skipped: 'warn',
  queued: 'neutral',
};

export const outcomeTone = (outcome: DeliveryOutcome): Tone => OUTCOME_TONE[outcome];

/** The wall clock at the site for an instant, as a UTC-read Date. */
function siteLocal(instant: Instant): Date {
  return new Date(new Date(instant.utc).getTime() + instant.tzOffsetMinutes * 60_000);
}

const pad = (n: number) => String(n).padStart(2, '0');
const keyOf = (d: Date) => `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;

/** "2026-11-10": the site's calendar day of this instant. */
export const siteDayKey = (instant: Instant): string => keyOf(siteLocal(instant));

/** The site's today and yesterday, from the offset on this instant. */
function siteToday(instant: Instant): { today: string; yesterday: string } {
  const now = Date.now() + instant.tzOffsetMinutes * 60_000;
  return { today: keyOf(new Date(now)), yesterday: keyOf(new Date(now - 86_400_000)) };
}

const dayFormats = new Map<string, Intl.DateTimeFormat>();

/** The heading of a day group: Today, Yesterday, or "Tuesday, 10 Nov". */
export function dayLabel(
  instant: Instant,
  language: Language,
  words: { today: string; yesterday: string },
): string {
  const key = siteDayKey(instant);
  const { today, yesterday } = siteToday(instant);
  if (key === today) return words.today;
  if (key === yesterday) return words.yesterday;
  let f = dayFormats.get(language);
  if (!f) {
    f = new Intl.DateTimeFormat(language === 'ar' ? 'ar-EG-u-nu-latn' : 'en-GB', {
      weekday: 'long', day: 'numeric', month: 'short', timeZone: 'UTC',
    });
    dayFormats.set(language, f);
  }
  return f.format(siteLocal(instant));
}

/** The newest page plus whatever "Show more" appended, each id once: a delete
 *  moves older rows up into the newest page, and a row must not show twice. */
export function dedupeById(rows: readonly DeliveryRow[]): DeliveryRow[] {
  const seen = new Set<string>();
  return rows.filter((r) => !seen.has(r.id) && !!seen.add(r.id));
}

export interface DayGroup {
  key: string;
  label: string;
  rows: DeliveryRow[];
}

/** Consecutive rows of one site day, newest first, under one heading. */
export function groupByDay(
  rows: readonly DeliveryRow[],
  labelOf: (row: DeliveryRow) => string,
): DayGroup[] {
  const out: DayGroup[] = [];
  for (const row of rows) {
    const key = siteDayKey(row.at);
    const last = out[out.length - 1];
    if (last && last.key === key) last.rows.push(row);
    else out.push({ key, label: labelOf(row), rows: [row] });
  }
  return out;
}

/** "N left": the engine's total minus what is on screen. */
export const leftOf = (total: number, shown: number): number => Math.max(0, total - shown);

/** The card's "N of M" line shows only when the engine holds more than the card. */
export const cardFootShown = (total: number, shown: number): boolean => total > shown;

/** Which lead sentence the page opens with. */
export function sentLead(
  recipient: string,
  everything: number,
): { key: 'v2.sent.leadPlain' | 'v2.sent.leadOne' | 'v2.sent.lead'; n?: number } {
  if (recipient) return { key: 'v2.sent.leadPlain' };
  if (everything === 1) return { key: 'v2.sent.leadOne' };
  if (everything > 1) return { key: 'v2.sent.lead', n: everything };
  return { key: 'v2.sent.leadPlain' };
}

/** Pills with nothing behind them are hidden, unless one is the chosen filter. */
export function visibleOutcomes(
  counts: Partial<Record<DeliveryOutcome, number>>,
  selected: DeliveryOutcome | '',
): DeliveryOutcome[] {
  return OUTCOMES.filter((o) => (counts[o] ?? 0) > 0 || selected === o);
}

/** A message a courier still holds cannot be deleted, so it cannot be chosen. */
export const selectable = (rows: readonly DeliveryRow[]): string[] =>
  rows.filter((r) => r.outcome !== 'queued').map((r) => r.id);

/** The recipient filter's tokens: '' is everybody, '-' is "no recipient". The
 *  chosen one stays in the list even when the engine no longer lists it. */
export function recipientOptions(
  people: readonly DeliveryRecipientCount[],
  chosen: string,
): string[] {
  const ids = people.map((p) => p.id ?? '-');
  if (chosen && !ids.includes(chosen)) ids.push(chosen);
  return ['', ...ids];
}

/** The person's name for a recipient token, or the token if unknown. */
export function recipientName(
  people: readonly DeliveryRecipientCount[],
  id: string,
  noRecipient: string,
): string {
  return id === '-' ? noRecipient : people.find((p) => p.id === id)?.name ?? id;
}
