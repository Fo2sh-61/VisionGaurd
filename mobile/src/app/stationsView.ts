import type { Translate } from '@/app/LanguageContext';
import { formatHms, formatWatched, stationStateLabel } from '@/services/format';
import type { Language } from '@/i18n';
import type { StationCard, StationState, TimelineBar } from '@/types';

/*  Work stations: what is true and how it is worded, once (spec 030).
 *  Shared byte for byte between the console and the phone
 *  (`tools/check_parity.py`). Pure: no hooks, no markup. Each page keeps its
 *  own ticking `useEffect`, its own markup and its own CSS. */

/** The list's poll. The figures are a cheap sum in the engine's database, so
 *  this costs the Jetson almost nothing; at 5 s the clocks moved in visible
 *  jumps (Mohamed, 15 Nov 2026). */
export const STATIONS_REFRESH_MS = 2_000;
/** The open station's poll: its clocks are the ones being watched. */
export const STATION_DETAIL_REFRESH_MS = 1_000;
/** Between polls the clocks tick on from the engine's last figures, but never
 *  more than this far past them: a late poll pauses a clock rather than let it
 *  invent time somebody may not have spent. */
export const TICK_CAP_S = 3;

/** The shape's colour per state, from the design (STC). A state colour, never
 *  who is standing there. */
export const SHAPE: Record<StationState, { fill: string; stroke: string }> = {
  on: { fill: 'rgba(62,199,118,.22)', stroke: '#3ec776' },
  away: { fill: 'rgba(223,162,63,.26)', stroke: '#dfa23f' },
  absent: { fill: 'rgba(229,86,74,.28)', stroke: '#e5564a' },
  notStarted: { fill: 'rgba(160,170,165,.16)', stroke: '#9aa59f' },
  closed: { fill: 'rgba(160,170,165,.16)', stroke: '#9aa59f' },
  unknown: { fill: 'rgba(160,170,165,.16)', stroke: '#9aa59f' },
};

export const SEGMENT_COLOUR = {
  on: 'var(--ac)',
  away: 'var(--am)',
  absent: 'var(--rd)',
} as const;

export const EVENT_COLOUR: Record<string, string> = {
  atStation: 'var(--ac)',
  leftStation: 'var(--am)',
  absenceAlert: 'var(--rd)',
  acknowledged: 'var(--tx2)',
};

/** "07:00" as "7:00 AM" (Arabic: "7:00 ص"), the way the design words hours. */
export function clock12(hhmm: string, language: Language): string {
  const [h, m] = hhmm.split(':');
  const n = Number(h);
  if (!/^\d{1,2}$/.test(h ?? '') || !/^\d{2}/.test(m ?? '')) return hhmm;
  if (!Number.isFinite(n) || m === undefined) return hhmm;
  const pm = n >= 12;
  const suffix = language === 'ar' ? (pm ? 'م' : 'ص') : (pm ? 'PM' : 'AM');
  return `${n % 12 || 12}:${m.slice(0, 2)} ${suffix}`;
}

/** A station that is open right now: somebody is, or is not, there. */
export function isOpenState(state: StationState): boolean {
  return state === 'on' || state === 'away' || state === 'absent';
}

/** The three clocks of a station. `extra` is the seconds since the answer
 *  arrived, capped; only the running clock gets it. `null` stays null (not
 *  measured), never 0. `current` is the state's own clock, none while the
 *  engine is still checking or in a state that is not a person here or not. */
export function stationFigures(s: StationCard, sinceAnswerSeconds: number): {
  work: number | null; away: number | null; current: number | null;
} {
  const extra = Math.min(TICK_CAP_S, Math.max(0, sinceAnswerSeconds));
  const out = s.state === 'away' || s.state === 'absent';
  return {
    work: s.workSeconds === null ? null : s.workSeconds + (s.state === 'on' ? extra : 0),
    away: s.absentSeconds === null ? null : s.absentSeconds + (out ? extra : 0),
    current: s.stateSeconds !== undefined && (s.state === 'on' || out) && !s.confirming
      ? s.stateSeconds + extra : null,
  };
}

/** "On station · 0:01:02", "Away from station · 0:00:05". */
export function stateClockText(s: StationCard, current: number | null, t: Translate): string | null {
  if (current === null) return null;
  const key = s.state === 'on' ? 'v2.stations.clockOn'
    : s.state === 'absent' ? 'v2.stations.clockAbsent' : 'v2.stations.clockAway';
  return t(key, { time: formatHms(current) });
}

/** The counts over the open stations, and the average rate. A station nobody
 *  has watched yet adds nothing: "not watched" is not 0%. */
export function stationSummary(stations: StationCard[]): {
  open: StationCard[]; staffed: number; away: number; absent: number;
  unknown: StationCard[]; averageRate: number | null;
} {
  const open = stations.filter((s) => isOpenState(s.state));
  const rated = open.filter((s) => s.rate !== null);
  return {
    open,
    staffed: open.filter((s) => s.state === 'on').length,
    away: open.filter((s) => s.state === 'away').length,
    absent: open.filter((s) => s.state === 'absent').length,
    unknown: stations.filter((s) => s.state === 'unknown'),
    averageRate: rated.length > 0
      ? rated.reduce((n, s) => n + (s.rate ?? 0), 0) / rated.length : null,
  };
}

export function assignedLine(s: StationCard, t: Translate): string {
  if (!s.assigneeId) return t('stations.anyoneCounts');
  if (s.assigneeMissing) return t('stations.assigneeMissing');
  if (s.faceCheck === 'facesTooSmall') return t('stations.facesTooSmall');
  if (s.faceCheck === 'noPhoto') {
    return s.assigneeName
      ? t('v2.stations.noPhoto', { name: s.assigneeName })
      : t('v2.stations.noPhotoNoName');
  }
  // IT gets the id and no name (spec 022): "a person", not who.
  return s.assigneeName
    ? t('stations.assignedTo', { name: s.assigneeName })
    : t('stations.assignedToPerson');
}

export function stateName(s: StationCard, t: Translate, language: Language): string {
  switch (s.state) {
    case 'on': return t('v2.stations.stOn');
    case 'away': return t('v2.stations.stAway');
    case 'absent': return t('v2.stations.stAbsent');
    case 'notStarted': return t('v2.stations.stClosed');
    default: return stationStateLabel(s.state, language);
  }
}

/** The chip: "Away · since 09:41", "Not started · opens 09:00". A card keeps
 *  to the state when the extra is a sentence (the reason is in the notice
 *  above the grid). */
export function chipText(s: StationCard, withReason: boolean, t: Translate, language: Language): string {
  // Just started: the engine has not seen enough to say Away yet.
  if (s.confirming && s.state === 'away') return t('v2.stations.checking');
  const state = stateName(s, t, language);
  if ((s.state === 'away' || s.state === 'absent') && s.since) {
    return t('v2.stations.chipSince', { state, time: clock12(s.since, language) });
  }
  if (s.state === 'notStarted' && s.opensAt) {
    return t('v2.stations.chipOpens', { state, time: clock12(s.opensAt, language) });
  }
  if (withReason && s.state === 'unknown' && s.unknownReason) {
    return t('v2.stations.chipReason', { state, reason: t(`stations.unknown.${s.unknownReason}`) });
  }
  return state;
}

export function hoursLine(
  s: StationCard, t: Translate, language: Language,
  workingHours: { from: string; to: string } | null,
): string {
  const w = s.watched;
  if (w.mode === 'always') return t('v2.stations.allDay');
  if (w.mode === 'custom' && w.from && w.to) {
    return t('v2.stations.timedCustom', {
      a: clock12(w.from, language), b: clock12(w.to, language),
    });
  }
  if (w.mode === 'working') {
    return workingHours
      ? t('v2.stations.duringHours', {
        a: clock12(workingHours.from, language), b: clock12(workingHours.to, language),
      })
      : t('v2.stations.duringHoursUnset');
  }
  if (w.mode === 'outsideWorking') return t('v2.stations.timedOutside');
  return formatWatched(w, language);
}

export function eventLabel(kind: string, t: Translate, minutes?: number, who?: string): string {
  switch (kind) {
    case 'atStation': return t('v2.stations.evAt');
    case 'leftStation': return t('v2.stations.evLeft');
    case 'absenceAlert': return t('v2.stations.evAlert', { n: minutes ?? 0 });
    default: return t('v2.stations.evAck', { who: who ?? '' });
  }
}

export interface TimelineSegment {
  key: string;
  /** null is a gap between engine bars: the track colour, never a state. */
  state: TimelineBar['state'] | null;
  width: number;
  title?: string;
}

/** The bars in order, with an unlabelled spacer wherever the engine left a
 *  gap. Widths are fractions of the timeline's own length. */
export function timelineSegments(bars: TimelineBar[]): TimelineSegment[] {
  const segments: TimelineSegment[] = [];
  let cursor = 0;
  [...bars].sort((a, b) => a.start - b.start).forEach((b, i) => {
    if (b.start > cursor) segments.push({ key: `gap${i}`, state: null, width: b.start - cursor });
    segments.push({ key: `${b.from}-${i}`, state: b.state, width: b.width, title: `${b.from} - ${b.to}` });
    cursor = Math.max(cursor, b.start + b.width);
  });
  return segments;
}
