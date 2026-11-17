/** What the Attendance page decides, shared by the console and the phone
 *  (spec 030): which day is shown, which rows a filter keeps, what the five
 *  tiles count, when the register may be drawn at all, and the words under the
 *  doorway strip. Pure: no screen code, so the two pages cannot disagree. */

import type { Language } from '@/i18n';
import type { Translate } from '@/app/LanguageContext';
import type { Camera, Register, RegisterRow, RegisterStatus, Tone } from '@/types';

export type Filter = 'all' | RegisterStatus;

export const TILES: {
  filter: Filter;
  key: 'everyone' | 'onTime' | 'late' | 'notArrived' | 'excused';
  tone: Tone;
}[] = [
  { filter: 'all', key: 'everyone', tone: 'neutral' },
  { filter: 'on_time', key: 'onTime', tone: 'good' },
  { filter: 'late', key: 'late', tone: 'warn' },
  { filter: 'absent', key: 'notArrived', tone: 'bad' },
  { filter: 'excused', key: 'excused', tone: 'neutral' },
];

export const BOX_COLOUR: Record<RegisterStatus, string> = {
  on_time: 'var(--ac)',
  late: 'var(--am)',
  absent: 'var(--rd)',
  excused: 'var(--tx3)',
  unknown: 'var(--line)',
};

export const EVERYONE = 'Everyone';

/** The picker cannot offer a future day; a typed one is pulled back to today. */
export function chosenDate(date: string, today: string): string {
  return date && date <= today ? date : today;
}

/** What one tile counts. Nothing is counted before a register is loaded. */
export function tileCount(current: Register | null, filter: Filter): number {
  if (!current) return 0;
  switch (filter) {
    case 'all': return current.expected;
    case 'on_time': return current.onTime;
    case 'late': return current.late;
    case 'absent': return current.absent;
    case 'excused': return current.excused;
    default: return 0;
  }
}

/** The rows a filter and a search keep (name or group, any case). */
export function filterRows(rows: RegisterRow[], filter: Filter, query: string): RegisterRow[] {
  const q = query.trim().toLowerCase();
  return rows.filter((r) =>
    (filter === 'all' || r.status === filter)
    && (!q || r.name.toLowerCase().includes(q) || r.group.toLowerCase().includes(q)));
}

/** A person is named by id (People) or by name (`?person=<name>`). */
export function findPerson(rows: RegisterRow[], key: string | null): RegisterRow | null {
  const k = key?.trim().toLowerCase();
  return k
    ? rows.find((r) => (r.id && r.id === key) || r.name.toLowerCase() === k) ?? null
    : null;
}

/** Whether the tiles and the list may be drawn. A day nothing was recorded on
 *  is never drawn as everybody absent; a past day with nobody expected is not
 *  "nobody enrolled". */
export function registerView(
  current: Register | null, recognitionOff: boolean, isPast: boolean,
): { nobodyEnrolled: boolean; showRegister: boolean } {
  const nobodyEnrolled = !!current && current.recorded && current.expected === 0 && !isPast;
  const showRegister = !!current && !recognitionOff && current.recorded && !nobodyEnrolled;
  return { nobodyEnrolled, showRegister };
}

/** The grey line above the doorway tiles. */
export function doorwayNote(t: Translate, current: Register | null, doorways: Camera[]): string {
  return [
    current && current.recognitionElsewhere > 0
      ? t('attendance.doorwayNoteElsewhere', { count: current.recognitionElsewhere })
      : t('v2.attendance.doorwayNote'),
    doorways.some((c) => c.offline) ? t('attendance.offlineNote') : '',
  ].filter(Boolean).join(' ');
}

/** The label under one box of the last-seven strip: "Today", else the short
 *  weekday (read at noon so a time zone cannot slip it a day). */
export function weekdayLabel(dateIso: string, today: string, language: Language, t: Translate): string {
  return dateIso === today
    ? t('v2.attendance.today')
    : new Date(`${dateIso}T12:00:00`).toLocaleDateString(
      language === 'ar' ? 'ar-EG' : 'en-GB', { weekday: 'short' });
}
