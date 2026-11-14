import type { ReactNode } from 'react';
import type { Tone } from '@/types';

/** The row of figure tiles on a screen's head (attendance, car plates, stations,
 *  cameras). Tiles are white cards with a 2px edge that takes the tile's colour
 *  while the tile is the active filter.
 *
 *  StatTiles
 *    columns  a number for that many equal columns, or omit to let the tiles
 *             fill the row (`minWidth`, default 150px, is the narrowest a tile
 *             gets before the row wraps)
 *
 *  StatTile
 *    label    small grey caption above the number
 *    value    the big number, tabular figures; pass a string such as "-" when
 *             the engine cannot say - never a made-up 0
 *    tone     colours the number: good green, warn amber, bad red, neutral ink
 *    note     optional small grey line under the number (makes the tile taller)
 *    onClick  makes the tile a button
 *    active   draws the 2px edge in the tile's colour */
export function StatTiles({ columns, minWidth = 150, children }: {
  columns?: number;
  minWidth?: number;
  children: ReactNode;
}) {
  const template = columns
    ? `repeat(${columns}, minmax(0, 1fr))`
    : `repeat(auto-fit, minmax(${minWidth}px, 1fr))`;
  return (
    <div className="v2-tiles" style={{ gridTemplateColumns: template }}>
      {children}
    </div>
  );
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
  const className = note ? 'v2-tile v2-tile--noted' : 'v2-tile';
  const body = (
    <>
      <span className="v2-tile__label">{label}</span>
      <span className="v2-tile__value" style={{ color: muted ? 'var(--tx2)' : color }}>{value}</span>
      {note && <span className="v2-tile__note">{note}</span>}
    </>
  );
  const style = { borderColor: active ? color : 'transparent' };
  return onClick ? (
    <button type="button" className={className} style={style} aria-pressed={active} onClick={onClick}>
      {body}
    </button>
  ) : (
    <div className={className} style={style}>{body}</div>
  );
}
