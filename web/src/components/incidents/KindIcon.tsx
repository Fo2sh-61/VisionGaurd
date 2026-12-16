import { CHIP } from '@/app/zonesView';
import { KIND_ICON, kindTone } from '@/app/incidentsView';
import type { IncidentKind } from '@/services/wire';

/** The tone-coloured tile with a kind's glyph, in the table and the panel. */
export function KindIcon({ kind, large }: { kind: IncidentKind; large?: boolean }) {
  const tone = CHIP[kindTone(kind)];
  return (
    <span className={`inc__icon${large ? ' inc__icon--lg' : ''}`} style={tone} aria-hidden="true">
      <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d={KIND_ICON[kind]} />
      </svg>
    </span>
  );
}
