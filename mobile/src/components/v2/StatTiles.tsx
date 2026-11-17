import type { ReactNode } from 'react';
import type { Tone } from '@/types';

/** The row of figure tiles on a screen's head, on a phone (spec 030; the
 *  console's `components/v2/StatTiles.tsx` with the same props, so a page's
 *  code ports unchanged).
 *
 *  On a phone the tiles sit two to a row and an odd last tile takes the whole
 *  row (the design's fold); turned sideways they spread across. That is all
 *  CSS (`.pstats` in `styles/v2.css`): `columns` and `minWidth` are accepted
 *  for the console's sake and ignored, because app.css folds any inline
 *  `grid-template-columns` into a single column.
 *
 *  StatTile
 *    value    the big number; a string such as "-" when the engine cannot
 *             say - never a made-up 0
 *    tone     colours the number: good green, warn amber, bad red, neutral ink
 *    onClick  makes the tile a button (a filter); `active` draws its edge */
export function StatTiles({ children }: {
  columns?: number;
  minWidth?: number;
  children: ReactNode;
}) {
  return <div className="pstats">{children}</div>;
}

const TONE: Record<Tone, string> = {
  good: 'var(--ac)',
  warn: 'var(--am)',
  bad: 'var(--rd)',
  neutral: 'var(--tx)',
};

export function StatTile({ label, value, tone = 'neutral', note, onClick, active, muted }: {
  label: ReactNode;
  value: ReactNode;
  tone?: Tone;
  note?: ReactNode;
  onClick?: () => void;
  active?: boolean;
  /** Draw the number in the secondary text colour (design: Excused). */
  muted?: boolean;
}) {
  const color = TONE[tone];
  const body = (
    <>
      <span className="pstat__label">{label}</span>
      <span className="pstat__value" style={{ color: muted ? 'var(--tx2)' : color }}>{value}</span>
      {note && <span className="pstat__note">{note}</span>}
    </>
  );
  const style = { borderColor: active ? color : 'transparent' };
  return onClick ? (
    <button type="button" className="pstat" style={style} aria-pressed={active} onClick={onClick}>
      {body}
    </button>
  ) : (
    <div className="pstat" style={style}>{body}</div>
  );
}
