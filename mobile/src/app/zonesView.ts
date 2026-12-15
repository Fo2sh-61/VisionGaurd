import type { Translate } from '@/app/LanguageContext';
import { formatCount, zoneStatusLabel, zoneStatusTone } from '@/services/format';
import type { Language } from '@/i18n';
import type { Breach, Tone, ZoneCard } from '@/types';

/** What Restricted zones decides and says, once, for the console and the
 *  phone. Pure sums and strings, no markup (spec 030).
 *
 *  Rules that keep it honest: a zone nobody can read shows a dash, never a
 *  made-up 0 (rule 4); "inside now" needs the zone to be watching as well as
 *  the engine to say the person has not left. */

export type Period = 'today' | 'last7';

/** `?window=` from Ask: today, last7 or last30. The page has two periods, so
 *  last30 folds into last7; anything else is today. */
export function periodFromWindow(param: string | null): Period {
  return param === 'last7' || param === 'last30' ? 'last7' : 'today';
}

/** The design's chip colours for a tone: the colour and its soft background. */
export const CHIP: Record<Tone, { color: string; background: string }> = {
  good: { color: 'var(--ac)', background: 'var(--chip)' },
  warn: { color: 'var(--am)', background: 'var(--am-bg)' },
  bad: { color: 'var(--rd)', background: 'var(--rd-bg)' },
  neutral: { color: 'var(--tx2)', background: 'var(--line)' },
};

export const chipOf = (zone: ZoneCard) => CHIP[zoneStatusTone(zone.status)];

export function statusText(
  zone: ZoneCard, language: Language, t: Translate, hours?: { from: string; to: string } | null,
): string {
  switch (zone.status) {
    case 'personInZone': return t('v2.zones.inside');
    case 'clear': return t('v2.zones.clear');
    case 'paused':
      // "Paused by Dina · 14:02" when the engine says who and when; never a guess.
      return zone.pausedBy
        ? t('v2.zones.pausedShort', { who: zone.pausedAt ? `${zone.pausedBy} · ${zone.pausedAt}` : zone.pausedBy })
        : t('v2.zones.paused');
    case 'outsideHours':
      // Outside its hours means it starts watching at closing time.
      return hours && zone.watched.mode === 'outsideWorking'
        ? t('v2.zones.watchingFrom', { from: hours.to })
        : zoneStatusLabel(zone.status, language);
    default: return zoneStatusLabel(zone.status, language);
  }
}

/** The time of the newest entry that is still going on in a zone that is
 *  being watched, or null: "Someone inside since 15:17". */
export function insideSince(zone: ZoneCard, breaches: Breach[]): string | null {
  if (zone.status !== 'personInZone') return null;
  return breaches.find((b) => b.open === true)?.time ?? null;
}

/** The design's short form: "40 s", "3 min", "1 h 05 min". */
export function shortDuration(b: Breach, t: Translate): string {
  const s = b.dwellSeconds;
  if (s === undefined) return b.duration;
  if (s < 60) return t('v2.zones.durSec', { n: Math.round(s) });
  if (s < 3600) return t('v2.zones.durMin', { n: Math.round(s / 60) });
  return t('v2.zones.durHour', { h: Math.floor(s / 3600), m: String(Math.round((s % 3600) / 60)).padStart(2, '0') });
}

export function scheduleText(
  zone: ZoneCard, hours: { from: string; to: string } | null, t: Translate,
): string {
  const w = zone.watched;
  if (w.mode === 'always') return t('v2.zones.schedAlways');
  if (w.mode === 'custom') {
    return t('v2.zones.schedCustom', { a: w.from ?? '--:--', b: w.to ?? '--:--' });
  }
  if (w.mode === 'working') return t('v2.zones.schedWorking');
  // Outside working hours runs from the end of the day to its start.
  return hours
    ? t('v2.zones.schedAfter', { a: hours.to, b: hours.from })
    : t('v2.zones.schedAfterNoHours');
}

/** The count, or a dash when the engine cannot say - never a made-up 0. */
export const countText = (zone: ZoneCard, language: Language): string =>
  zone.inZoneNow === null ? '—' : formatCount(zone.inZoneNow, language);

export function zoneTotals(zones: ZoneCard[]) {
  const watching = zones.filter((z) => z.status === 'personInZone' || z.status === 'clear').length;
  const paused = zones.filter((z) => z.status === 'paused').length;
  const unreadable = zones.filter((z) => z.status === 'cameraOffline' || z.status === 'detectorStopped').length;
  const inNow = zones.reduce((n, z) => n + (z.inZoneNow ?? 0), 0);
  const entriesToday = zones.reduce((n, z) => n + z.detectionsToday, 0);
  return {
    watching, paused, unreadable, inNow, entriesToday,
    /** A dash when some zones cannot be read and none of the others has anyone. */
    inNowUnknown: unreadable > 0 && inNow === 0,
  };
}

export const eventIsInside = (b: Breach, zone: ZoneCard): boolean => b.open === true && zone.enabled;

/** What a row without a playable clip says: the engine's own reason, unless
 *  the clip was replaced or no reason was given. */
export const eventClipNote = (b: Breach, t: Translate): string =>
  b.clipState === 'replaced' || !b.clipReason ? t('v2.zones.noClip') : b.clipReason;
