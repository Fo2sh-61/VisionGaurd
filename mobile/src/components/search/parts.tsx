import type { Language } from '@/i18n';
import { HOME_ICON, iconFor } from '@/app/navigation';
import { KIND_ICON } from '@/app/incidentsView';
import type { ToolId } from '@/types';

/** The small drawings the search rows share (the console's
 *  `components/search/parts.tsx`, without its camera stills: the phone's search
 *  draws a glyph, never a picture, so no name or face can show in it). */

export function Glyph({ d, size = 18, stroke = 1.5 }: { d: string; size?: number; stroke?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 18 18" fill="none"
      stroke="currentColor" strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round">
      <path d={d} />
    </svg>
  );
}

export function KindGlyph({ kind, size = 18 }: { kind: keyof typeof KIND_ICON; size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d={KIND_ICON[kind]} />
    </svg>
  );
}

export const pageIcon = (page: ToolId | 'home'): string => (page === 'home' ? HOME_ICON : iconFor(page));

export const CAMERA_GLYPH = iconFor('cameras');

/** EN: first letters of the first two words. AR: the first letter of the first word. */
export function initials(name: string, language: Language): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return '';
  if (language === 'ar') return Array.from(words[0])[0] ?? '';
  return words.slice(0, 2).map((w) => Array.from(w)[0] ?? '').join('').toUpperCase();
}
