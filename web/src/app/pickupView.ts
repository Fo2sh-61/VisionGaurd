import type { Translate } from '@/app/LanguageContext';
import type { Language, MessageKey } from '@/i18n';
import { formatDayMonthYear } from '@/services/format';
import type { PickupReason, PickupResult, PickupRow, Relation } from '@/services/wire';
import type { Tone } from '@/types';

/** What the People links and the Pickup log decide and say, once (spec 038,
 *  slice 3). Pure functions and strings, no markup, no React: the console and
 *  the phone hold this file byte-for-byte (`tools/check_parity.py`).
 *
 *  Rules that keep it honest (AGENTS.md): the engine sends codes and dates and
 *  every sentence is built here (rule 4); a match is "Sure" or "Not sure",
 *  never a percent, because a similarity score is not a probability (rule 5);
 *  nothing here says a message was sent. */

/** The relations an adult can have to a child, in the order the form offers
 *  them. */
export const RELATIONS: Relation[] = [
  'mother', 'father', 'grandparent', 'aunt', 'uncle', 'sibling', 'nanny', 'driver', 'other',
];

const RELATION_KEY: Record<Relation, MessageKey> = {
  mother: 'v2.people.relMother',
  father: 'v2.people.relFather',
  grandparent: 'v2.people.relGrandparent',
  aunt: 'v2.people.relAunt',
  uncle: 'v2.people.relUncle',
  sibling: 'v2.people.relSibling',
  nanny: 'v2.people.relNanny',
  driver: 'v2.people.relDriver',
  other: 'v2.people.relOther',
};

/** The relation in words, or "" when nobody said. */
export function relationLabel(t: Translate, relation: Relation | null | undefined): string {
  return relation && RELATION_KEY[relation] ? t(RELATION_KEY[relation]) : '';
}

/** Today as "YYYY-MM-DD" on this computer's clock. The engine decides every
 *  permission against the site's own date; this only words a date it sent. */
export function todayIso(now: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
}

/** Whole days from one "YYYY-MM-DD" to another (negative when it is earlier). */
export function daysBetween(from: string, to: string): number {
  const a = Date.parse(`${from}T00:00:00Z`);
  const b = Date.parse(`${to}T00:00:00Z`);
  return Math.round((b - a) / 86_400_000);
}

/** No end date, still valid, or ended. The last valid day is inclusive, so a
 *  permission ending today is still valid today. */
export type LinkState = 'open' | 'valid' | 'ended';

export function linkState(validUntil: string | null | undefined, today: string): LinkState {
  if (!validUntil) return 'open';
  return validUntil < today ? 'ended' : 'valid';
}

export const linkTone = (state: LinkState): Tone =>
  state === 'ended' ? 'bad' : state === 'valid' ? 'good' : 'neutral';

/** "No end date", "Until 30 Jun 2027" or "Ended 30 Jun 2026". */
export function linkText(
  t: Translate,
  language: Language,
  validUntil: string | null | undefined,
  today: string,
): string {
  const state = linkState(validUntil, today);
  if (state === 'open' || !validUntil) return t('v2.people.linkNoEnd');
  const d = formatDayMonthYear(validUntil, language);
  return t(state === 'ended' ? 'v2.people.linkEnded' : 'v2.people.linkUntil', { d });
}

/** The tone of a result. Green is a face that matched an allowed adult; red is
 *  a face that matched someone not allowed; amber is "a person should look". */
export const resultTone = (result: PickupResult): Tone =>
  result === 'authorised' ? 'good' : result === 'notAuthorised' ? 'bad' : 'warn';

const REASON_KEY: Record<PickupReason, MessageKey> = {
  permissionEnded: 'v2.pickup.whyPermissionEnded',
  notLinked: 'v2.pickup.whyNotLinked',
  noAdult: 'v2.pickup.whyNoAdult',
  twoAdults: 'v2.pickup.whyTwoAdults',
  unknownFace: 'v2.pickup.whyUnknownFace',
  lowScore: 'v2.pickup.whyLowScore',
};

/** Why a row is not plainly authorised, built from the code and the date. */
export function reasonText(t: Translate, language: Language, row: PickupRow): string {
  if (!row.reason) return '';
  const d = row.reasonDate ? formatDayMonthYear(row.reasonDate, language) : '';
  return t(REASON_KEY[row.reason], { d });
}

/** "Authorised", "Not authorised · permission ended 30 Jun 2026",
 *  "Not sure · a face that is not on file". */
export function resultText(t: Translate, language: Language, row: PickupRow): string {
  const head = resultHead(t, row);
  const why = reasonText(t, language, row);
  return why ? `${head} · ${why}` : head;
}

/** The result alone, without its reason: the chip in the table. */
export function resultHead(t: Translate, row: PickupRow): string {
  return row.result === 'authorised'
    ? t(row.sure ? 'v2.pickup.resAuthorisedSure' : 'v2.pickup.resAuthorised')
    : t(row.result === 'notAuthorised' ? 'v2.pickup.resNotAuthorised' : 'v2.pickup.resNotSure');
}

/** A row waits for a person when it is not sure or not authorised and nobody
 *  has checked it. */
export const needsCheck = (row: PickupRow): boolean =>
  row.result !== 'authorised' && !row.checkedAt;

/** The name on a row: a person who was removed keeps their name as text and
 *  says so; no name at all is said in words, never left blank. */
export function childName(t: Translate, row: PickupRow): string {
  if (!row.childName) return t('v2.pickup.noChild');
  return row.childRemoved ? `${row.childName} (${t('v2.pickup.removed')})` : row.childName;
}

export function adultName(t: Translate, row: PickupRow): string {
  if (!row.adultName) {
    if (row.reason === 'unknownFace') return t('v2.pickup.unknownAdult');
    return row.reason === 'twoAdults' ? t('v2.pickup.twoAdults') : t('v2.pickup.noAdult');
  }
  return row.adultRemoved ? `${row.adultName} (${t('v2.pickup.removed')})` : row.adultName;
}

/** What the Today column of a child or an adult says, from today's pickup rows
 *  (newest first). Empty when no row names them: no row is not "absent", it is
 *  only that no door camera saw them. "Left", "Picked up" and "Arrived" are
 *  only for a row whose result is authorised; any other row says what it was
 *  ("Needs a check", "Not authorised"), never that the person left. */
function todayRow(kind: 'Child' | 'Adult', id: string, rows: PickupRow[]) {
  const mine = rows.filter((r) => (kind === 'Adult' ? r.adultId === id : r.childId === id));
  const ok = mine.filter((r) => r.result === 'authorised');
  if (kind === 'Adult') {
    const left = ok.find((r) => r.kind === 'pickup');
    return left ?? mine.find((r) => r.kind === 'pickup') ?? null;
  }
  return ok.find((r) => r.kind === 'pickup') ?? ok.find((r) => r.kind === 'arrival') ?? mine[0] ?? null;
}

export function todayFor(
  t: Translate,
  language: Language,
  kind: 'Child' | 'Adult',
  id: string,
  rows: PickupRow[],
  format: (at: PickupRow['at'], language: Language) => string,
): string {
  const row = todayRow(kind, id, rows);
  if (!row) return '';
  const at = format(row.at, language);
  if (row.result === 'notAuthorised') return t('v2.people.todayNotAuth', { t: at });
  if (row.result === 'notSure') {
    return t(needsCheck(row) ? 'v2.people.todayCheck' : 'v2.people.todayChecked', { t: at });
  }
  if (kind === 'Adult') return t('v2.people.todayPicked', { t: at });
  return t(row.kind === 'pickup' ? 'v2.people.todayLeft' : 'v2.people.todayArrived', { t: at });
}

/** The colour of that sentence: amber for a row that waits for a person, red
 *  for one that was not authorised, neutral otherwise. */
export function todayToneFor(
  kind: 'Child' | 'Adult',
  id: string,
  rows: PickupRow[],
): Tone | 'neutral' {
  const row = todayRow(kind, id, rows);
  if (!row || row.result === 'authorised') return 'neutral';
  return row.result === 'notAuthorised' ? 'bad' : needsCheck(row) ? 'warn' : 'neutral';
}
