import type { Language } from '@/i18n';
import { HOME_ICON, iconFor } from '@/app/navigation';
import { KIND_ICON } from '@/app/incidentsView';
import { isPaired } from '@/services/relay';
import type { Instant } from '@/services/wire';
import type { Camera, ToolId } from '@/types';

/** Small drawing pieces the search rows and the preview share (spec 038,
 *  search everything, S-D7). Pictures of cameras here are stills: a plain
 *  `<img>` of the latest snapshot, never the live frame with its recognition
 *  boxes, so no name can appear in the search. */

/** A line glyph from the sidebar's 18 box. */
export function Glyph({ d, size = 16, stroke = 1.5 }: { d: string; size?: number; stroke?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 18 18" fill="none"
      stroke="currentColor" strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round">
      <path d={d} />
    </svg>
  );
}

/** The incident kinds' glyph, on its 24 box. */
export function KindGlyph({ kind, size = 16 }: { kind: keyof typeof KIND_ICON; size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d={KIND_ICON[kind]} />
    </svg>
  );
}

export const pageIcon = (page: ToolId | 'home'): string => (page === 'home' ? HOME_ICON : iconFor(page));

/** The camera glyph of the sidebar. */
export const CAMERA_GLYPH = iconFor('cameras');

/** EN: first letters of the first two words. AR: the first letter of the first word. */
export function initials(name: string, language: Language): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return '';
  if (language === 'ar') return Array.from(words[0])[0] ?? '';
  return words.slice(0, 2).map((w) => Array.from(w)[0] ?? '').join('').toUpperCase();
}

export const cameraUp = (c: Camera): boolean => !c.offline && !c.switchedOff;

/** True when this console is paired with a site through the relay: the plain
 *  `<img>` of a snapshot cannot reach it, so the search says so instead. */
export const stillsBlocked = (): boolean => isPaired();

/** A still of a camera's latest picture. `stamp` is the cache-buster, so the
 *  browser does not hand back a picture from an earlier visit. */
export function stillUrl(c: Camera, stamp: number, width: number): string | null {
  // Over remote access the snapshot address is the box's own, which this
  // device cannot reach: no picture is drawn (see `stillsBlocked`).
  if (stillsBlocked()) return null;
  return c.snapshotUrl ? `${c.snapshotUrl}?t=${stamp}&width=${width}` : null;
}

/** A UTC instant as the site's own clock reads it, from the site's time zone
 *  (never the viewer's, never a borrowed offset). Null when the zone is not
 *  known or not valid, so the caller shows "No record" instead of a guess. */
export function zonedInstant(utc: string, timezone: string): Instant | null {
  const ms = Date.parse(utc);
  if (!timezone || !Number.isFinite(ms)) return null;
  try {
    const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', {
      timeZone: timezone, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric',
      hour: 'numeric', minute: 'numeric', second: 'numeric',
    }).formatToParts(ms).map((p) => [p.type, p.value]));
    const local = Date.UTC(
      Number(parts.year), Number(parts.month) - 1, Number(parts.day),
      Number(parts.hour) % 24, Number(parts.minute), Number(parts.second));
    return { utc, tzOffsetMinutes: Math.round((local - Math.floor(ms / 1000) * 1000) / 60_000) };
  } catch {
    return null;
  }
}
