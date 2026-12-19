import type { ReactNode } from 'react';
import { useState } from 'react';
import { useLanguage, useT } from '@/app/LanguageContext';
import { isLive, ringDash, supTone, type SupTone } from '@/app/insightsView';
import { formatCount } from '@/services/format';
import type { Block } from '@/services/wire';

/** The small drawing and card parts every Insights section shares. Plain SVG
 *  and CSS, like the rest of the console: no chart package. */

/** A donut: `fraction` of the circle in the accent colour. `null` draws only
 *  the track, because a missing figure is not an empty ring. */
export function Ring({ fraction, size, stroke = 3.2, tone = 'good', children }: {
  fraction: number | null;
  size: number;
  stroke?: number;
  tone?: SupTone;
  children?: ReactNode;
}) {
  return (
    <span className="ins__ring" style={{ width: size, height: size }}>
      <svg viewBox="0 0 36 36" width={size} height={size} aria-hidden="true">
        <circle cx="18" cy="18" r="15.9155" fill="none" stroke="var(--line)" strokeWidth={stroke} />
        {fraction !== null && (
          <circle
            cx="18" cy="18" r="15.9155" fill="none" strokeWidth={stroke} strokeLinecap="round"
            className={`ins__arc ins__arc--${tone}`}
            strokeDasharray={ringDash(fraction)} transform="rotate(-90 18 18)"
          />
        )}
      </svg>
      {children && <span className="ins__ringlabel">{children}</span>}
    </span>
  );
}

/** The colour class of a room's percentage on the shared scale. */
export const toneClass = (fraction: number | null, good: number, low: number): string =>
  `ins__tone--${supTone(fraction, good, low)}`;

/** A line over equally spaced points. A `null` breaks the line, because a gap
 *  was not measured and is not a drop to zero. */
export function LineChart({ values, label }: { values: (number | null)[]; label: string }) {
  const present = values.filter((v): v is number => v !== null);
  const max = present.length ? Math.max(...present, 1) : 1;
  const w = 600;
  const h = 90;
  const x = (i: number) => (values.length <= 1 ? w / 2 : (i / (values.length - 1)) * w);
  const y = (v: number) => h - 4 - (v / max) * (h - 12);
  const runs: string[] = [];
  let run: string[] = [];
  values.forEach((v, i) => {
    if (v === null) {
      if (run.length) runs.push(run.join(' '));
      run = [];
    } else {
      run.push(`${x(i).toFixed(1)},${y(v).toFixed(1)}`);
    }
  });
  if (run.length) runs.push(run.join(' '));
  return (
    <svg viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" className="ins__line" role="img"
      aria-label={label}>
      <line x1="0" y1={h - 1} x2={w} y2={h - 1} stroke="var(--line)" strokeWidth="1" />
      {runs.map((points, n) => (
        points.includes(' ')
          ? <polyline key={n} points={points} fill="none" stroke="var(--ac)" strokeWidth="2"
            vectorEffect="non-scaling-stroke" />
          : (() => {
            const [px, py] = points.split(',');
            return <circle key={n} cx={px} cy={py} r="2.5" fill="var(--ac)" />;
          })()
      ))}
    </svg>
  );
}

/** Words for a block that has nothing to draw. */
export function BlockNotice({ block, reasonLine }: {
  block: Pick<Block, 'state'>;
  reasonLine: string | null;
}) {
  const t = useT();
  const off = block.state === 'unavailable';
  return (
    <div className={`ins__notice ${off ? 'ins__notice--off' : ''}`} role="status">
      {!off && <strong>{t('v2.insights.noDataYet')}</strong>}
      {reasonLine && <span>{reasonLine}</span>}
      {off && !reasonLine && <span>{t('v2.insights.noDataYet')}</span>}
    </div>
  );
}

/** One card of the page (or one sub-section of a card): the title, the
 *  "See the numbers" switch, the one-line take, then the figures, or the
 *  reason there are none. Every section can show its numbers as a table, which
 *  is also how a reader who cannot see the chart reads it. */
export function Section({
  title, block, days, take, reasonLine, sub = false, note, children,
}: {
  title: string;
  block: Pick<Block, 'state' | 'recordedDays'>;
  /** Nursery days in the period, for the "uses N of M days" line. */
  days: number;
  take: string | null;
  reasonLine: string | null;
  sub?: boolean;
  /** A standing line under the figures (a scope note, a "not yet checked"). */
  note?: ReactNode;
  children: (numbers: boolean) => ReactNode;
}) {
  const t = useT();
  const { language } = useLanguage();
  const [numbers, setNumbers] = useState(false);
  const live = isLive(block.state);
  const partial = live && block.recordedDays !== null && days > 1 && block.recordedDays < days;
  const Wrap = sub ? 'div' : 'section';
  return (
    <Wrap className={sub ? 'ins__sub' : 'ins__card'} aria-label={title}>
      <div className="ins__head">
        {sub ? <h3 className="ins__title ins__title--sub">{title}</h3> : <h2 className="ins__title">{title}</h2>}
        {live && (
          <button type="button" className="linkbtn ins__toggle" aria-pressed={numbers}
            onClick={() => setNumbers(!numbers)}>
            {t(numbers ? 'v2.insights.showChart' : 'v2.insights.showNumbers')}
          </button>
        )}
      </div>
      {live && take && <p className="ins__take">{take}</p>}
      {live ? children(numbers) : <BlockNotice block={block} reasonLine={reasonLine} />}
      {live && note}
      {partial && (
        <p className="ins__foot">
          {t('v2.insights.coverage', {
            n: formatCount(block.recordedDays ?? 0, language), m: formatCount(days, language),
          })}
        </p>
      )}
    </Wrap>
  );
}

/** A plain table for the "numbers" view. Cells are already words. */
export function NumbersTable({ head, rows }: { head: string[]; rows: string[][] }) {
  return (
    <div className="ins__tablewrap">
      <table className="ins__table">
        <thead>
          <tr>{head.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((c, j) => (j === 0 ? <th key={j} scope="row">{c}</th> : <td key={j}>{c}</td>))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
